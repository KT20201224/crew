"""Streamlit 프론트엔드: CrewAI 식당 협상 대화 뷰어 + 실시간 실행."""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any

import streamlit as st
import yaml
from dotenv import load_dotenv

from crew.config.agent_card import SAMPLE_PERSONAS, PersonaCard, persona_to_agent_vars
from crew.config.restaurant_card import (
    SAMPLE_RESTAURANTS,
    RestaurantCard,
    format_restaurant_list,
)
from crew.tools.persona_loader import load_personas_from_mongo, load_restaurants_from_mongo

load_dotenv()
logging.basicConfig(level=logging.INFO)

CONFIG_DIR = Path(__file__).parent / "src" / "crew" / "config"

PHASE_DISPLAY = {
    "phase_1_discussion": ("Phase 1: Discussion", "💬"),
    "phase_2_selection": ("Phase 2: Selection", "📋"),
    "phase_2_5_allergy_check": ("Phase 2.5: Allergy Check", "🏥"),
    "phase_3_scoring": ("Phase 3: Scoring", "⭐"),
    "phase_4_debate": ("Phase 4: Debate", "🗣️"),
    "phase_5_ranking": ("Phase 5: Final Ranking", "🏆"),
    "phase_6_vote": ("Phase 6: Virtual Vote", "🗳️"),
}

AGENT_AVATARS = {
    "facilitator": "🎯",
    "allergy_checker": "🏥",
}
PARTICIPANT_AVATARS = ["🧑", "👩", "👨", "👧", "🧔", "👱", "👲", "🧕"]


def _load_yaml(filename: str) -> dict[str, Any]:
    with open(CONFIG_DIR / filename, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _get_avatar(agent_name: str, persona_names: list[str]) -> str:
    if agent_name in AGENT_AVATARS:
        return AGENT_AVATARS[agent_name]
    if agent_name in persona_names:
        idx = persona_names.index(agent_name)
        return PARTICIPANT_AVATARS[idx % len(PARTICIPANT_AVATARS)]
    return "🤖"


def _display_name(agent_name: str) -> str:
    if agent_name == "facilitator":
        return "진행자"
    if agent_name == "allergy_checker":
        return "알레르기 전문가"
    return agent_name


# ──────────────────────────────────────────────
# Streamlit UI
# ──────────────────────────────────────────────

st.set_page_config(page_title="식당 협상 시뮬레이션", page_icon="🍽️", layout="wide")
st.title("🍽️ 식당 협상 시뮬레이션")

tab_viewer, tab_run = st.tabs(["📖 결과 뷰어", "🚀 실시간 실행"])

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Tab 1: 결과 뷰어
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

with tab_viewer:
    st.subheader("저장된 협상 결과 보기")

    # Golden / Candidate 파일 탐색
    golden_dir = Path("data/golden")
    candidate_dir = Path("data/candidate")

    golden_files = sorted(golden_dir.glob("*.json")) if golden_dir.exists() else []
    candidate_files = sorted(candidate_dir.glob("*.json")) if candidate_dir.exists() else []

    col1, col2 = st.columns(2)

    with col1:
        source_type = st.radio(
            "보기 유형",
            ["Candidate (로컬 모델)", "Golden (GPT-4o)"],
            horizontal=True,
        )

    files = candidate_files if "Candidate" in source_type else golden_files
    if not files:
        st.info("결과 파일이 없습니다. 먼저 `python -m crew.eval generate` 또는 `run`을 실행하세요.")
        st.stop()

    with col2:
        selected_file = st.selectbox(
            "파일 선택",
            options=files,
            format_func=lambda p: p.name,
        )

    if selected_file:
        data = json.loads(selected_file.read_text(encoding="utf-8"))
        phases = data.get("phases", [])

        # 메타 정보
        meta_cols = st.columns(3)
        if "model_name" in data:
            meta_cols[0].metric("모델", data["model_name"])
        if "golden_run_id" in data:
            meta_cols[1].metric("Golden Run ID", data["golden_run_id"][:12])
        elif "run_id" in data:
            meta_cols[1].metric("Run ID", data["run_id"][:12])
        meta_cols[2].metric("Phase 수", f"{len(phases)}개")

        st.divider()

        # 페르소나 이름 목록 (아바타 매핑용)
        persona_names = []
        for p in phases:
            name = p["agent_name"]
            if name not in ("facilitator", "allergy_checker") and name not in persona_names:
                persona_names.append(name)

        # Phase 필터
        all_phase_keys = []
        for p in phases:
            if p["phase"] not in all_phase_keys:
                all_phase_keys.append(p["phase"])

        phase_filter = st.multiselect(
            "Phase 필터",
            options=all_phase_keys,
            default=all_phase_keys,
            format_func=lambda k: PHASE_DISPLAY.get(k, (k, ""))[0],
        )

        # 대화 표시
        current_phase = None
        for p in phases:
            if p["phase"] not in phase_filter:
                continue

            # Phase 헤더
            if p["phase"] != current_phase:
                current_phase = p["phase"]
                label, emoji = PHASE_DISPLAY.get(current_phase, (current_phase, "📌"))
                st.markdown(f"### {emoji} {label}")

            # 에이전트 메시지
            avatar = _get_avatar(p["agent_name"], persona_names)
            display = _display_name(p["agent_name"])

            with st.chat_message(name=p["agent_name"], avatar=avatar):
                st.markdown(f"**{display}**")
                st.markdown(p["output_raw"])

        # JSON 원본 보기
        with st.expander("📄 JSON 원본"):
            st.json(data)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Tab 2: 실시간 실행
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

with tab_run:
    st.subheader("실시간 협상 실행")

    with st.sidebar:
        st.header("실행 설정")
        topic = st.text_input("회의 주제", value="팀 회식 식당 정하기")

        all_personas = list(SAMPLE_PERSONAS)
        try:
            mongo_personas = load_personas_from_mongo()
            if mongo_personas:
                all_personas = mongo_personas
        except Exception:
            pass

        p_names = [p["name"] for p in all_personas]
        selected = st.multiselect(
            "참가자 선택 (2~8명)",
            options=p_names,
            default=p_names[:4],
        )
        verbose = st.checkbox("상세 로그 (verbose)", value=False)

        st.divider()
        for i, p in enumerate(all_personas):
            if p["name"] in selected:
                avatar = PARTICIPANT_AVATARS[i % len(PARTICIPANT_AVATARS)]
                allergies = ", ".join(p["allergies"]) if p["allergies"] else "없음"
                likes = ", ".join(p["like_categories"])
                st.markdown(f"{avatar} **{p['name']}** ({p['age']}세, {p['gender']})")
                st.caption(f"선호: {likes} | 알레르기: {allergies}")

    personas: list[PersonaCard] = [p for p in all_personas if p["name"] in selected]

    if len(personas) < 2:
        st.warning("참가자를 2명 이상 선택하세요.")
    elif st.button("🚀 협상 시작", type="primary", use_container_width=True):
        from crewai import Agent, Crew, Process, Task

        from crew.models import RankedRestaurantList
        from crew.tools.restaurant_search import RestaurantSearchTool

        def _interpolate(template: str, variables: dict[str, str]) -> str:
            result = template
            for key, value in variables.items():
                result = result.replace(f"{{{key}}}", value)
            return result

        def _inject_context(description: str, context_outputs: list[str]) -> str:
            if not context_outputs:
                return description
            context_str = "\n\n".join(
                f"[Result {i}]\n{output}" for i, output in enumerate(context_outputs, 1)
            )
            return f"{description}\n\nThis is the context you're working with:\n{context_str}"

        def _exec_phase(tasks: list[Task], agents: list[Agent]) -> list[str]:
            crew = Crew(
                agents=agents, tasks=tasks,
                process=Process.sequential, verbose=verbose,
            )
            crew.kickoff()
            return [t.output.raw for t in tasks]

        # 데이터 준비
        restaurants: list[RestaurantCard] = list(SAMPLE_RESTAURANTS)
        try:
            mongo_r = load_restaurants_from_mongo()
            if mongo_r:
                restaurants = mongo_r
        except Exception:
            pass

        restaurant_list_str = format_restaurant_list(restaurants)
        agents_config = _load_yaml("agents.yaml")
        tasks_config = _load_yaml("tasks.yaml")

        allergy_lines = []
        for p in personas:
            al = ", ".join(p["allergies"]) if p["allergies"] else "없음"
            allergy_lines.append(f"- {p['name']}: {al}")
        all_allergies_summary = "\n".join(allergy_lines)

        def _build_task_vars(persona: PersonaCard) -> dict[str, str]:
            p_vars = persona_to_agent_vars(persona)
            p_vars["topic"] = topic
            p_vars["restaurant_list"] = restaurant_list_str
            return p_vars

        search_tool = RestaurantSearchTool()
        persona_name_list = [p["name"] for p in personas]

        fac_cfg = agents_config["facilitator"]
        facilitator = Agent(
            role=fac_cfg["role"].strip(), goal=fac_cfg["goal"].strip(),
            backstory=fac_cfg["backstory"].strip(),
            verbose=verbose, allow_delegation=False,
        )

        ac_cfg = agents_config["allergy_checker"]
        allergy_checker = Agent(
            role=ac_cfg["role"].strip(), goal=ac_cfg["goal"].strip(),
            backstory=_interpolate(ac_cfg["backstory"], {"all_allergies_summary": all_allergies_summary}).strip(),
            verbose=verbose, allow_delegation=False,
        )

        participants: list[Agent] = []
        for persona in personas:
            p_cfg = agents_config["participant"]
            p_vars = persona_to_agent_vars(persona)
            participants.append(Agent(
                role=_interpolate(p_cfg["role"], p_vars).strip(),
                goal=_interpolate(p_cfg["goal"], p_vars).strip(),
                backstory=_interpolate(p_cfg["backstory"], p_vars).strip(),
                tools=[search_tool], verbose=verbose, allow_delegation=False,
            ))

        st.divider()
        start_time = time.time()

        # Phase 1
        with st.status("💬 Phase 1: Discussion...", expanded=True) as s:
            task_cfg = tasks_config["discussion_task"]
            p1_tasks = []
            for i, persona in enumerate(personas):
                v = _build_task_vars(persona)
                p1_tasks.append(Task(
                    description=_interpolate(task_cfg["description"], v),
                    expected_output=_interpolate(task_cfg["expected_output"], v),
                    agent=participants[i],
                ))
            discussion_outputs = _exec_phase(p1_tasks, participants)
            s.update(label="✅ Phase 1: Discussion 완료", state="complete")

        for i, (persona, output) in enumerate(zip(personas, discussion_outputs)):
            with st.chat_message(name=persona["name"], avatar=_get_avatar(persona["name"], persona_name_list)):
                st.markdown(f"**{persona['name']}** (Discussion)")
                st.markdown(output)

        # Phase 2
        with st.status("📋 Phase 2: Selection...", expanded=True) as s:
            task_cfg = tasks_config["selection_task"]
            sel_task = Task(
                description=_inject_context(task_cfg["description"], discussion_outputs),
                expected_output=task_cfg["expected_output"], agent=facilitator,
            )
            selection_output = _exec_phase([sel_task], [facilitator])[0]
            s.update(label="✅ Phase 2: Selection 완료", state="complete")

        with st.chat_message(name="facilitator", avatar="🎯"):
            st.markdown("**진행자** (Selection)")
            st.markdown(selection_output)

        # Phase 2.5
        with st.status("🏥 Phase 2.5: Allergy Check...", expanded=True) as s:
            task_cfg = tasks_config["allergy_check_task"]
            al_task = Task(
                description=_inject_context(task_cfg["description"], [selection_output]),
                expected_output=task_cfg["expected_output"], agent=allergy_checker,
            )
            allergy_output = _exec_phase([al_task], [allergy_checker])[0]
            s.update(label="✅ Phase 2.5: Allergy Check 완료", state="complete")

        with st.chat_message(name="allergy_checker", avatar="🏥"):
            st.markdown("**알레르기 전문가** (Allergy Check)")
            st.markdown(allergy_output)

        # Phase 3
        with st.status("⭐ Phase 3: Scoring...", expanded=True) as s:
            task_cfg = tasks_config["scoring_task"]
            p3_tasks = []
            for i, persona in enumerate(personas):
                v = _build_task_vars(persona)
                p3_tasks.append(Task(
                    description=_inject_context(
                        _interpolate(task_cfg["description"], v),
                        [selection_output, allergy_output],
                    ),
                    expected_output=_interpolate(task_cfg["expected_output"], v),
                    agent=participants[i],
                ))
            scoring_outputs = _exec_phase(p3_tasks, participants)
            s.update(label="✅ Phase 3: Scoring 완료", state="complete")

        for i, (persona, output) in enumerate(zip(personas, scoring_outputs)):
            with st.chat_message(name=persona["name"], avatar=_get_avatar(persona["name"], persona_name_list)):
                st.markdown(f"**{persona['name']}** (Scoring)")
                st.markdown(output)

        # Phase 4
        with st.status("🗣️ Phase 4: Debate...", expanded=True) as s:
            task_cfg = tasks_config["debate_task"]
            p4_tasks = []
            for i, persona in enumerate(personas):
                v = _build_task_vars(persona)
                p4_tasks.append(Task(
                    description=_inject_context(
                        _interpolate(task_cfg["description"], v), scoring_outputs,
                    ),
                    expected_output=_interpolate(task_cfg["expected_output"], v),
                    agent=participants[i],
                ))
            debate_outputs = _exec_phase(p4_tasks, participants)
            s.update(label="✅ Phase 4: Debate 완료", state="complete")

        for i, (persona, output) in enumerate(zip(personas, debate_outputs)):
            with st.chat_message(name=persona["name"], avatar=_get_avatar(persona["name"], persona_name_list)):
                st.markdown(f"**{persona['name']}** (Debate)")
                st.markdown(output)

        # Phase 5
        with st.status("🏆 Phase 5: Final Ranking...", expanded=True) as s:
            task_cfg = tasks_config["final_ranking_task"]
            final_task = Task(
                description=_inject_context(task_cfg["description"], debate_outputs + [allergy_output]),
                expected_output=task_cfg["expected_output"],
                agent=facilitator, output_pydantic=RankedRestaurantList,
            )
            final_crew = Crew(
                agents=[facilitator], tasks=[final_task],
                process=Process.sequential, verbose=verbose,
            )
            result = final_crew.kickoff()
            ranking_raw = result.raw
            s.update(label="✅ Phase 5: Final Ranking 완료", state="complete")

        with st.chat_message(name="facilitator", avatar="🎯"):
            st.markdown("**진행자** (Final Ranking)")
            st.markdown(ranking_raw)

        # Phase 6
        with st.status("🗳️ Phase 6: Virtual Vote...", expanded=True) as s:
            task_cfg = tasks_config["vote_task"]
            p6_tasks = []
            for i, persona in enumerate(personas):
                v = _build_task_vars(persona)
                p6_tasks.append(Task(
                    description=_inject_context(
                        _interpolate(task_cfg["description"], v), [ranking_raw],
                    ),
                    expected_output=_interpolate(task_cfg["expected_output"], v),
                    agent=participants[i],
                ))
            vote_outputs = _exec_phase(p6_tasks, participants)
            s.update(label="✅ Phase 6: Virtual Vote 완료", state="complete")

        for i, (persona, output) in enumerate(zip(personas, vote_outputs)):
            with st.chat_message(name=persona["name"], avatar=_get_avatar(persona["name"], persona_name_list)):
                st.markdown(f"**{persona['name']}** (Vote)")
                st.markdown(output)

        elapsed = time.time() - start_time
        st.divider()
        st.success(f"협상 완료! (소요시간: {elapsed:.0f}초)")

        if isinstance(result.pydantic, RankedRestaurantList):
            ranking = result.pydantic
            st.subheader("🏆 최종 Top 5")
            for r in ranking.restaurants:
                c1, c2 = st.columns([1, 4])
                with c1:
                    st.metric(label=f"#{r.rank}", value=f"{r.total_score}점")
                with c2:
                    st.markdown(f"**{r.place_name}** ({r.category_detail})")
                    if r.pros:
                        st.caption(f"👍 {', '.join(r.pros)}")
                    if r.allergy_warnings:
                        st.caption(f"⚠️ {', '.join(r.allergy_warnings)}")

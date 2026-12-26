"""Робоче місце фахівця з безпеки: база знань + команда агентів STRIDE.

Запуск: uv run streamlit run streamlit_app.py
"""

import pandas as pd
import streamlit as st

from workbench.service import WorkbenchService, build_service

MAX_TEAM_RUNS = 10
NODE_LABELS = {
    "intake": "Перевірка опису системи",
    "retrieve_context": "Пошук контрзаходів у базі знань",
    "dfd_builder": "Архітектор будує DFD",
    "dfd_check": "Перевірка DFD",
    "finder_str": "Пошук загроз S, T, R",
    "finder_ide": "Пошук загроз I, D, E",
    "finders": "Збирання загроз",
    "merge_threats": "Перевірка покриття STRIDE",
    "mitigation_planner": "Планування контрзаходів",
    "security_lead": "Керівник безпеки перевіряє план",
    "gate": "Рішення",
    "publish": "Формування моделі загроз",
    "reject": "Опис відхилено",
}

HISTORY_COLUMNS = {
    "id": "Id",
    "kind": "Тип",
    "created": "Час запуску",
    "input": "Запит",
    "llm_calls": "Викликів LLM",
    "tokens": "Токенів",
    "seconds": "Час, с",
    "stop_reason": "Причина зупинки",
    "rating": "Оцінка",
    "saved_path": "Збережено в",
}

st.set_page_config(page_title="Робоче місце фахівця з безпеки", layout="wide")


@st.cache_resource
def cached_service() -> WorkbenchService:
    return build_service()


def get_service() -> WorkbenchService | None:
    if "service" in st.session_state:
        return st.session_state["service"]
    try:
        return cached_service()
    except Exception as exc:
        st.error(f"Не вдалося запустити сервіс: {exc}")
        st.info(
            "Перевірте .env (GEMINI_API_KEY, OBSIDIAN_VAULT, CHROMA_PATH) "
            "і виконайте індексацію: uv run python -m kb.indexer"
        )
        return None


service = get_service()
if service is None:
    st.stop()

state = st.session_state
state.setdefault("messages", [])
state.setdefault("team_runs", 0)
state.setdefault("saved_path", None)

tab_ask, tab_team, tab_history = st.tabs(
    ["Питання до бази знань", "Модель загроз", "Історія і метрики"]
)

with tab_ask:
    for message in state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
    question = st.chat_input("Запитайте про захист баз даних або типові контрзаходи", key="kb_question")
    if question:
        state.messages.append({"role": "user", "content": question})
        with st.status("Агент шукає в базі знань…", expanded=False) as status:

            def log(event: dict) -> None:
                if event["author"] != "user" and event["text"]:
                    status.write(f"{event['author']}: {event['text'][:80]}")

            answer = service.ask(question, on_event=log)
            if answer.error:
                status.update(label="Модель недоступна", state="error")
            else:
                status.update(label="Відповідь готова", state="complete")
        if answer.error:
            state.messages.append({"role": "assistant", "content": f":warning: {answer.error}"})
            st.rerun()
        sources = "\n".join(f"- [{s['label']}]({s['url']})" for s in answer.sources)
        content = answer.linked_text + (
            f"\n\n**Фрагменти, знайдені агентом:**\n{sources}" if sources else ""
        )
        if answer.invalid_citations:
            content += "\n\n:warning: Посилання без підтвердження: " + ", ".join(
                answer.invalid_citations
            )
        state.messages.append({"role": "assistant", "content": content})
        st.rerun()

with tab_team:
    with st.form("team_form"):
        request = st.text_area(
            "Опис системи",
            height=120,
            placeholder="Користувачі, компоненти, сховища даних, зовнішні сервіси, як рухаються дані.",
        )
        submitted = st.form_submit_button(
            "Побудувати модель загроз", disabled=state.team_runs >= MAX_TEAM_RUNS
        )
    if state.team_runs >= MAX_TEAM_RUNS:
        st.warning(f"Досягнуто ліміт {MAX_TEAM_RUNS} запусків команди за сесію.")
    if submitted and not request.strip():
        st.warning("Опишіть систему: користувачі, компоненти, сховища даних, потоки даних.")
    if submitted and request.strip():
        state.team_runs += 1
        state.saved_path = None
        with st.status("Команда працює…", expanded=True) as status:

            def show(event: dict) -> None:
                base = event["node"].split("@")[0]
                if base in NODE_LABELS:
                    route = f" → {event['route']}" if event["route"] else ""
                    status.write(f"{NODE_LABELS[base]}{route}")

            state.last_run = service.run_team(request.strip(), on_event=show)
            if state.last_run.error:
                status.update(label="Модель недоступна", state="error", expanded=False)
            else:
                status.update(label="Готово", state="complete", expanded=False)

    run = state.get("last_run")
    if run and not run.completed:
        st.error(run.report or "Команда не сформувала модель загроз.")
    elif run:
        threats = len(run.csv.strip().splitlines()) - 1
        cols = st.columns(4)
        cols[0].metric("Загроз", threats)
        cols[1].metric("Раундів", run.state.get("rounds", "—"))
        cols[2].metric("Викликів LLM", sum(run.result.llm_calls.values()))
        cols[3].metric("Час, с", run.result.seconds)
        if str(run.state.get("kb_context", "")).startswith("NOT_FOUND"):
            st.caption("База знань не дала контрзаходів для цього опису (NOT_FOUND).")
        c1, c2 = st.columns(2)
        c1.download_button("Завантажити модель .md", run.report, file_name="threat-model.md")
        c2.download_button("Завантажити реєстр .csv", run.csv, file_name="threat-model.csv")
        st.subheader("Матриця «елемент × категорія STRIDE»")
        st.dataframe(pd.DataFrame(run.matrix), hide_index=True)
        st.markdown(run.linked_report)

        st.subheader("Перевірка людиною")
        reviewer = st.text_input("Ваше ім'я")
        confirmed = st.checkbox("DFD, загрози і контрзаходи перевірено мною")
        ready = confirmed and reviewer.strip()
        if not ready and not state.saved_path:
            st.caption("Щоб зберегти, введіть ім'я, натисніть Enter і поставте позначку.")
        if st.button(
            "Зберегти в Obsidian (Inbox)",
            disabled=not ready or bool(state.saved_path),
        ):
            path = service.save_model(run, reviewer, confirmed)
            state.saved_path = path.name
        if state.saved_path:
            st.success(f"Збережено: Inbox/{state.saved_path}. Переіндексуйте базу знань.")
        rating = st.feedback("thumbs", key=f"rate_{run.run_id}")
        if rating is not None:
            service.rate(run.run_id, positive=bool(rating))

with tab_history:
    summary = service.history.summary()
    cols = st.columns(5)
    cols[0].metric("Запусків", summary["runs"] or 0)
    cols[1].metric("Сер. викликів LLM", round(summary["avg_calls"] or 0, 1))
    cols[2].metric("Сер. час, с", round(summary["avg_seconds"] or 0, 1))
    share = summary["positive_share"]
    cols[3].metric("Позитивних оцінок", "—" if share is None else f"{share:.0%}")
    cols[4].metric("Збережено в базу", summary["saved"] or 0)
    rows = service.history.list()
    if rows:
        frame = pd.DataFrame(rows)
        st.dataframe(
            frame.astype(object).where(frame.notna(), "—").rename(columns=HISTORY_COLUMNS),
            hide_index=True,
        )
        st.download_button("Експорт CSV", frame.to_csv(index=False), file_name="runs.csv")
    else:
        st.caption("Запусків ще немає.")

with st.sidebar:
    st.header("Робоче місце фахівця з безпеки")
    st.caption("Етап ЖЦ ПЗ: 5 Тестування (тестування безпеки)")
    st.metric("Запусків команди в сесії", f"{state.team_runs} / {MAX_TEAM_RUNS}")
    st.caption(f"Сховище Obsidian: {service.vault_name or 'не налаштовано'}")

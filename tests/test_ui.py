"""Тести інтерфейсу Streamlit без браузера (streamlit.testing.v1.AppTest)."""

from streamlit.testing.v1 import AppTest

from app.agent import build_workflow
from tests.fixtures import REQUEST
from tests.scripted import FailingLlm

APP = "../streamlit_app.py"
SAVE = "Зберегти в Obsidian (Inbox)"


def start(service) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["service"] = service
    return at.run()


def test_three_tabs_and_no_errors(service):
    at = start(service)
    assert not at.exception
    assert [t.label for t in at.tabs] == [
        "Питання до бази знань",
        "Модель загроз",
        "Історія і метрики",
    ]


def test_chat_answer_with_obsidian_links(service):
    at = start(service)
    at.chat_input[0].set_value("Як зберігати яблука?").run()
    text = [m for m in at.chat_message if m.name == "assistant"][-1].markdown[0].value
    assert "(obsidian://open?vault=test-vault" in text
    assert "Фрагменти, знайдені агентом" in text


def test_team_run_matrix_and_human_approval(service):
    at = start(service)
    at.text_area[0].input(REQUEST)
    at.button[0].click().run()
    assert not at.exception
    assert any("Покриття STRIDE" in md.value for md in at.markdown)
    assert at.dataframe[0].value.shape[1] == 7  # елемент + 6 категорій
    save = next(b for b in at.button if b.label == SAVE)
    assert save.disabled
    assert any("Щоб зберегти" in c.value for c in at.caption)
    at.checkbox[0].check().run()
    assert next(b for b in at.button if b.label == SAVE).disabled  # без імені — ні
    at.text_input[0].input("Мельник").run()
    next(b for b in at.button if b.label == SAVE).click().run()
    assert any("Збережено: Inbox/" in s.value for s in at.success)
    assert len(list((service.vault / "Inbox").glob("*.md"))) == 1


def test_run_limit_disables_team_button(service):
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["service"] = service
    at.session_state["team_runs"] = 10
    at.run()
    assert at.button[0].disabled
    assert "ліміт" in at.warning[0].value


def test_missing_configuration_is_reported(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert "Не вдалося запустити сервіс" in at.error[0].value


def test_empty_description_shows_warning(service):
    at = start(service)
    at.button[0].click().run()
    assert "Опишіть систему" in at.warning[0].value
    assert service.history.summary()["runs"] in (0, None)


def test_history_has_ukrainian_columns(service):
    service.ask("Як зберігати яблука?")
    at = start(service)
    frame = at.dataframe[-1].value
    assert "Викликів LLM" in frame.columns and "Оцінка" in frame.columns
    assert frame["Оцінка"].iloc[0] == "—"


def test_model_error_shows_message_not_traceback(service):
    service.kb_agent.model = FailingLlm(model="failing")
    service.team_agent = build_workflow(FailingLlm(model="failing"))
    at = start(service)
    at.chat_input[0].set_value("Як зберігати яблука?").run()
    assert not at.exception
    text = [m for m in at.chat_message if m.name == "assistant"][-1].markdown[0].value
    assert "Модель недоступна (503 UNAVAILABLE)" in text

    at.tabs[1].text_area[0].input(REQUEST)
    at.button[0].click().run()
    assert not at.exception
    assert any("Модель недоступна" in e.value for e in at.error)

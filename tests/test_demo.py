"""Демонстраційний режим запускається без ключа і відповідає з посиланням."""

from streamlit.testing.v1 import AppTest


def test_demo_mode_runs_without_api_key(monkeypatch, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("DEMO_VAULT", str(tmp_path / "missing"))  # тестові нотатки
    at = AppTest.from_file("demo_app.py", default_timeout=60).run()
    assert not at.exception
    at.chat_input[0].set_value("Як зберігати яблука?").run()
    text = [m for m in at.chat_message if m.name == "assistant"][-1].markdown[0].value
    assert "Демо-режим" in text and "obsidian://open?vault=kb-vault-demo" in text


def test_first_question_with_bundled_vault(monkeypatch):
    monkeypatch.delenv("DEMO_VAULT", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "")
    at = AppTest.from_file("demo_app.py", default_timeout=60).run()
    at.chat_input[0].set_value("Яким параметром у MongoDB вимикають серверні скрипти?").run()
    at.run()
    assert not at.exception
    assert [m.name for m in at.chat_message] == ["user", "assistant"]
    answer = at.chat_message[1].markdown[0].value
    assert "NoSQL-ін'єкції" in answer and "vault=kb-vault-lr04" in answer

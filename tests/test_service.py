"""Сервіс без мережі: підмінні моделі, лексичні ембединги, тимчасові БД."""

import pytest

from app.agent import build_workflow
from tests.fixtures import MIT_M, REQUEST
from tests.scripted import FailingLlm


def test_team_gets_knowledge_base_context(service, team_model):
    events = []
    run = service.run_team(REQUEST, on_event=events.append)
    assert run.completed and run.csv.startswith("threat_id,category")
    assert run.state["kb_context"].startswith(("<fragment", "NOT_FOUND"))
    nodes = [e["node"].split("@")[0] for e in events]
    assert nodes.index("retrieve_context") < nodes.index("dfd_builder")
    assert MIT_M in team_model.calls
    row = service.history.get(run.run_id)
    assert row["kind"] == "team" and row["stop_reason"] == "approved" and row["llm_calls"] == 5


def test_ask_returns_verified_sources(service):
    answer = service.ask("Як зберігати яблука?")
    assert answer.invalid_citations == []
    assert any(s["label"].startswith("Яблуко#") for s in answer.sources)
    assert answer.sources[0]["url"].startswith("obsidian://open?vault=test-vault&file=")
    assert "](obsidian://open?vault=test-vault" in answer.linked_text


def test_ask_flags_unverified_citation(service):
    service.kb_agent.model.answer = "Відповідь [[Груша#Сорти груш]] і [[Слива#Сорти]]."
    answer = service.ask("Як зберігати яблука?")
    assert answer.invalid_citations == ["Слива#Сорти"]


def test_save_requires_confirmation_and_reviewer(service):
    run = service.run_team(REQUEST)
    with pytest.raises(PermissionError):
        service.save_model(run, reviewer="Мельник", confirmed=False)
    with pytest.raises(ValueError):
        service.save_model(run, reviewer="  ", confirmed=True)
    assert not (service.vault / "Inbox").exists()
    path = service.save_model(run, reviewer="Мельник", confirmed=True)
    assert path.parent.name == "Inbox"
    assert 'approved_by: "Мельник"' in path.read_text(encoding="utf-8")
    assert service.history.get(run.run_id)["saved_path"].startswith("Inbox/")


def test_rejected_request_cannot_be_saved(service):
    run = service.run_team("логін")
    assert not run.completed and run.csv == ""
    assert service.history.get(run.run_id)["stop_reason"] == "rejected"
    with pytest.raises(ValueError):
        service.save_model(run, reviewer="Мельник", confirmed=True)


def test_report_citations_become_obsidian_links(service):
    run = service.run_team(REQUEST)
    run.links = {"Яблуко#Як зберігати": "obsidian://open?vault=test-vault&file=a.md"}
    run.report = "Контрзахід [[Яблуко#Як зберігати]], інша [[Яблуко]] і [[Слива#Сорти]]."
    linked = run.linked_report
    assert "[Яблуко#Як зберігати](obsidian://open?vault=test-vault&file=a.md)" in linked
    assert "[Яблуко](obsidian://open?vault=test-vault&file=a.md)" in linked
    assert "[[Слива#Сорти]]" in linked


def test_model_error_is_logged_not_raised(service):
    service.kb_agent.model = FailingLlm(model="failing")
    answer = service.ask("Як зберігати яблука?")
    assert answer.error == "Модель недоступна (503 UNAVAILABLE). Спробуйте пізніше."
    assert answer.sources == []
    row = service.history.get(answer.run_id)
    assert row["stop_reason"] == "api_error" and row["llm_calls"] is None

    service.team_agent = build_workflow(
        FailingLlm(model="failing", code=429, status="RESOURCE_EXHAUSTED")
    )
    run = service.run_team(REQUEST)
    assert not run.completed
    assert run.report == "Модель недоступна (429 RESOURCE_EXHAUSTED). Спробуйте пізніше."
    assert service.history.get(run.run_id)["stop_reason"] == "api_error"
    assert service.history.summary()["avg_calls"] is None

"""Сервісний шар: усе, що вміє робоче місце, без залежності від інтерфейсу."""

import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote

import httpx
from google.genai import errors as genai_errors

from .exporters import save_to_vault, stride_matrix, threats_of, to_csv, to_vault_note
from .runner import OnEvent, RunResult, run_agent
from .storage import HistoryStore

SOURCE = re.compile(r'source="\[\[([^\]]+)\]\]" path="([^"]+)"')
CITATION = re.compile(r"\[\[([^\]]+)\]\]")
MODEL_ERRORS = (genai_errors.APIError, httpx.HTTPError)


def model_error_text(exc: Exception) -> str:
    """Текст для людини, коли модель недоступна навіть після повторів клієнта."""
    if isinstance(exc, genai_errors.APIError):
        return f"Модель недоступна ({exc.code} {exc.status}). Спробуйте пізніше."
    return "Немає з'єднання з моделлю. Перевірте мережу і спробуйте пізніше."


def link_citations(text: str, urls: dict[str, str]) -> str:
    """[[Нотатка#Розділ]] -> посилання на нотатку в Obsidian; невідомі цитати не змінюються."""
    by_note = {label.split("#")[0]: url for label, url in urls.items()}

    def link(m: re.Match) -> str:
        label = m.group(1)
        url = urls.get(label) or by_note.get(label.split("#")[0])
        return f"[{label}]({url})" if url else m.group(0)

    return CITATION.sub(link, text)


@dataclass
class Answer:
    run_id: str
    text: str
    sources: list[dict]
    invalid_citations: list[str]
    result: RunResult
    error: str | None = None

    @property
    def linked_text(self) -> str:
        """[[Нотатка#Розділ]] у відповіді -> посилання, що відкриває нотатку в Obsidian."""
        return link_citations(self.text, {s["label"]: s["url"] for s in self.sources})


@dataclass
class TeamRun:
    run_id: str
    request: str
    state: dict
    report: str
    csv: str
    matrix: list[dict]
    result: RunResult
    links: dict[str, str] = field(default_factory=dict)
    error: str | None = None

    @property
    def completed(self) -> bool:
        return bool(self.state.get("report"))

    @property
    def linked_report(self) -> str:
        """Звіт для екрана: цитати нотаток стають посиланнями на Obsidian."""
        return link_citations(self.report, self.links)


class WorkbenchService:
    def __init__(
        self,
        team_agent,
        kb_agent,
        history: HistoryStore,
        vault: Path | None = None,
        vault_name: str = "",
    ):
        self.team_agent, self.kb_agent = team_agent, kb_agent
        self.history, self.vault, self.vault_name = history, vault, vault_name

    def obsidian_url(self, path: str) -> str:
        """URI, що відкриває нотатку в застосунку Obsidian."""
        return f"obsidian://open?vault={quote(self.vault_name)}&file={quote(path)}"

    def ask(self, question: str, on_event: OnEvent | None = None) -> Answer:
        """UC1: відповідь з бази знань з перевіреними посиланнями на нотатки."""
        started = time.perf_counter()
        try:
            result = run_agent(self.kb_agent, question, on_event)
        except MODEL_ERRORS as exc:
            message, run_id = self._log_failure("ask", question, exc, started)
            return Answer(run_id, message, [], [], RunResult({}, [], message), error=message)
        found = {}
        for output in result.tool_outputs:
            for label, path in SOURCE.findall(output):
                found[label] = path
        cited = CITATION.findall(result.final_text)
        known_notes = {label.split("#")[0] for label in found}
        invalid = sorted(
            {c for c in cited if c not in found and c.split("#")[0] not in known_notes}
        )
        sources = [
            {"label": label, "path": path, "url": self.obsidian_url(path)}
            for label, path in found.items()
        ]
        run_id = self.history.add(
            "ask",
            question,
            result.final_text,
            sum(result.llm_calls.values()),
            result.tokens,
            result.seconds,
            details={"sources": list(found), "invalid": invalid},
        )
        return Answer(run_id, result.final_text, sources, invalid, result)

    def run_team(self, request: str, on_event: OnEvent | None = None) -> TeamRun:
        """UC2: команда агентів будує модель загроз; UC3: артефакти .md і .csv."""
        started = time.perf_counter()
        try:
            result = run_agent(self.team_agent, request, on_event)
        except MODEL_ERRORS as exc:
            message, run_id = self._log_failure("team", request, exc, started)
            empty = RunResult({}, [], message)
            return TeamRun(run_id, request, {}, message, "", [], empty, error=message)
        state = result.state
        report = state.get("report") or result.final_text
        threats = threats_of(state) if state.get("report") else []
        run_id = self.history.add(
            "team",
            request,
            report,
            sum(result.llm_calls.values()),
            result.tokens,
            result.seconds,
            state.get("stop_reason", "rejected" if not state.get("report") else ""),
            details={
                "rounds": state.get("rounds"),
                "threats": len(threats),
                "kb_context_found": not str(state.get("kb_context", "NOT_FOUND")).startswith(
                    "NOT_FOUND"
                ),
                "llm_calls": result.llm_calls,
            },
        )
        if not state.get("report"):
            return TeamRun(run_id, request, state, report, "", [], result)
        links = {
            label: self.obsidian_url(path)
            for label, path in SOURCE.findall(str(state.get("kb_context", "")))
        }
        return TeamRun(
            run_id, request, state, report, to_csv(state), stride_matrix(state), result, links
        )

    def _log_failure(self, kind: str, text: str, exc: Exception, started: float) -> tuple[str, str]:
        """Fallback: помилка моделі не ламає інтерфейс і потрапляє в журнал.

        Виклики, токени і час лишаються NULL, щоб не псувати середні метрики.
        """
        message = model_error_text(exc)
        seconds = round(time.perf_counter() - started, 2)
        run_id = self.history.add(
            kind,
            text,
            message,
            None,
            None,
            None,
            "api_error",
            details={"error": message, "seconds_to_error": seconds},
        )
        return message, run_id

    def save_model(self, run: TeamRun, reviewer: str, confirmed: bool) -> Path:
        """UC4: людина перевірила модель загроз — вона стає нотаткою бази знань."""
        if not confirmed:
            raise PermissionError("human confirmation is required")
        if not reviewer.strip():
            raise ValueError("reviewer name is required")
        if not run.completed:
            raise ValueError("nothing to save: the team did not produce a report")
        if not self.vault:
            raise RuntimeError("vault is not configured")
        note = to_vault_note(run.report, run.run_id, reviewer.strip(), run.request)
        title = "Модель загроз " + run.request.split(":")[0][:50]
        path = save_to_vault(self.vault, note, title)
        self.history.mark_saved(run.run_id, str(path.relative_to(self.vault.resolve())))
        return path

    def rate(self, run_id: str, positive: bool) -> None:
        """UC5: оцінка користувача потрапляє в журнал."""
        self.history.rate(run_id, int(positive))


def build_service() -> WorkbenchService:
    """Робоча конфігурація з .env: Gemini, Chroma, сховище Obsidian, SQLite."""
    import os

    from app.agent import build_workflow, gemini
    from app.kb_assistant import build_kb_assistant
    from kb.tools import build_tools

    if not os.getenv("GEMINI_API_KEY"):
        raise RuntimeError("GEMINI_API_KEY is not set")
    tools = build_tools()
    team = build_workflow(gemini(), kb_search=tools.search_knowledge)
    assistant = build_kb_assistant(gemini(), tools)
    history = HistoryStore(os.getenv("WORKBENCH_DB", "workbench.db"))
    return WorkbenchService(
        team, assistant, history, tools.vault, os.getenv("OBSIDIAN_VAULT_NAME", tools.vault.name)
    )

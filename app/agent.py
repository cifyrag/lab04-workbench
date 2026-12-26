"""Команда агентів ЛР 3 (модель загроз STRIDE) + вузол контексту з бази знань ЛР 2."""

import os
from collections.abc import Callable

from google.adk import Context, Workflow
from google.adk.models import Gemini
from google.adk.models.base_llm import BaseLlm
from google.adk.workflow import JoinNode
from google.genai import types

from .agents import build_agents
from .nodes import dfd_check, gate, intake, merge_threats, publish, reject

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
KB_QUERY = (
    "Контрзаходи безпеки для сховища даних: автентифікація, ролі і найменші привілеї, "
    "шифрування, аудит, мережева ізоляція, ін'єкції. Система: "
)

KbSearch = Callable[[str], str]


def gemini(model: str | None = None) -> Gemini:
    return Gemini(
        model=model or os.getenv("GEMINI_MODEL", MODEL),
        retry_options=types.HttpRetryOptions(attempts=5),
    )


def build_workflow(model: BaseLlm | str, kb_search: KbSearch | None = None) -> Workflow:
    a = build_agents(model)
    finders = JoinNode(name="finders")

    def retrieve_context(ctx: Context, node_input):
        """Детермінований RAG-крок: контрзаходи з бази знань для планувальника."""
        request = ctx.state.get("request", "")
        ctx.state["kb_context"] = (
            kb_search(KB_QUERY + request) if kb_search else "NOT_FOUND: no knowledge base"
        )
        return node_input

    return Workflow(
        name="stride_team",
        max_concurrency=2,
        edges=[
            ("START", intake),
            (intake, {"ok": retrieve_context, "reject": reject}),
            (retrieve_context, a["dfd_builder"]),
            (a["dfd_builder"], dfd_check),
            (
                dfd_check,
                {"ok": (a["finder_str"], a["finder_ide"]), "fix": a["dfd_builder"]},
            ),
            (a["finder_str"], finders),
            (a["finder_ide"], finders),
            (finders, merge_threats),
            (
                merge_threats,
                {"ok": a["mitigation_planner"], "retry": (a["finder_str"], a["finder_ide"])},
            ),
            (a["mitigation_planner"], a["security_lead"], gate),
            (gate, {"revise": a["mitigation_planner"], "publish": publish}),
        ],
    )

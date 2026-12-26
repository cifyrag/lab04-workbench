"""Демонстраційний режим без ключа API: підмінні моделі й лексичні ембединги.

PYTHONPATH=. uv run streamlit run tests/demo_app.py
Сховище: копія DEMO_VAULT (типово kb-vault-lr04) або тестові нотатки.
"""

import os
import re
import shutil
import tempfile
from collections.abc import AsyncGenerator
from pathlib import Path

import chromadb
import streamlit as st
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from app.agent import build_workflow
from app.kb_assistant import build_kb_assistant
from kb.embedder import HashEmbedder
from kb.indexer import index_vault
from kb.store import KnowledgeStore
from kb.tools import KnowledgeTools
from tests.conftest import write_vault
from tests.fixtures import team_script
from tests.scripted import ScriptedLlm
from workbench.service import WorkbenchService
from workbench.storage import HistoryStore

ROOT = Path(__file__).resolve().parents[1]
FRAGMENT = re.compile(r'<fragment source="\[\[([^\]]+)\]\]"[^>]*>(.*?)</fragment>', re.DOTALL)
WORD = re.compile(r"\w{4,}")


def stems(text: str) -> set[str]:
    return {w[:5] for w in WORD.findall(text.lower())}


class DemoKbLlm(BaseLlm):
    """Шукає за питанням користувача і цитує фрагмент з найбільшою кількістю спільних слів."""

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        last = llm_request.contents[-1].parts[0]
        if last.function_response:
            question = stems(
                next(
                    (p.text for c in reversed(llm_request.contents) for p in c.parts if p.text),
                    "",
                )
            )
            found = FRAGMENT.findall(
                "\n".join(map(str, (last.function_response.response or {}).values()))
            )
            best = max(found, key=lambda f: len(question & stems(f[1])), default=None)
            text = (
                f"Демо-режим: найближчий фрагмент бази знань — [[{best[0]}]]."
                if best
                else "Демо-режим: у базі знань немає відповіді (NOT_FOUND)."
            )
            part = types.Part(text=text)
        else:
            part = types.Part(
                function_call=types.FunctionCall(
                    name="search_knowledge", args={"query": last.text or ""}
                )
            )
        yield LlmResponse(content=types.Content(role="model", parts=[part]))


def demo_service() -> WorkbenchService:
    tmp = Path(tempfile.mkdtemp())
    source = (ROOT / os.getenv("DEMO_VAULT", "kb-vault-lr04")).resolve()
    vault = tmp / "kb-vault-demo"
    if source.is_dir():
        shutil.copytree(source, vault, ignore=shutil.ignore_patterns(".obsidian", "Inbox"))
    else:
        write_vault(vault)
    store = KnowledgeStore(
        HashEmbedder(), "demo_kb", client=chromadb.PersistentClient(path=str(tmp / "chroma"))
    )
    index_vault(vault, store)
    tools = KnowledgeTools(store, vault, top_k=8, max_distance=0.9)
    team = ScriptedLlm(model="demo", script=team_script())
    return WorkbenchService(
        build_workflow(team, kb_search=tools.search_knowledge),
        build_kb_assistant(DemoKbLlm(model="demo"), tools),
        HistoryStore(tmp / "history.db"),
        vault,
        source.name if source.is_dir() else "kb-vault-demo",
    )


if "service" not in st.session_state:
    st.session_state["service"] = demo_service()
exec((ROOT / "streamlit_app.py").read_text(encoding="utf-8"))

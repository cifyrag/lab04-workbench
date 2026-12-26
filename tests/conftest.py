"""Фікстури: база знань на тестовому сховищі і сервіс із підмінними моделями."""

from pathlib import Path

import chromadb
import pytest

from app.agent import build_workflow
from app.kb_assistant import build_kb_assistant
from kb.embedder import HashEmbedder
from kb.indexer import index_vault
from kb.store import KnowledgeStore
from kb.tools import KnowledgeTools
from tests.fixtures import team_script
from tests.scripted import ScriptedLlm, ToolCallingLlm
from tests.vault_notes import NOTES
from workbench.service import WorkbenchService
from workbench.storage import HistoryStore


def write_vault(root: Path) -> Path:
    for rel, text in NOTES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


@pytest.fixture
def vault(tmp_path) -> Path:
    return write_vault(tmp_path / "vault")


@pytest.fixture
def kb_tools(vault, tmp_path) -> KnowledgeTools:
    store = KnowledgeStore(
        HashEmbedder(), "test_kb", client=chromadb.PersistentClient(path=str(tmp_path / "chroma"))
    )
    index_vault(vault, store)
    return KnowledgeTools(store, vault, top_k=3, max_distance=0.9)


@pytest.fixture
def team_model() -> ScriptedLlm:
    return ScriptedLlm(model="scripted", script=team_script())


@pytest.fixture
def service(kb_tools, vault, tmp_path, team_model) -> WorkbenchService:
    kb_model = ToolCallingLlm(
        model="scripted",
        calls=[("search_knowledge", {"query": "зберігання яблук"})],
        answer="Яблука зберігають у погребі до весни [[Яблуко#Зберігання яблук]].",
    )
    return WorkbenchService(
        team_agent=build_workflow(team_model, kb_search=kb_tools.search_knowledge),
        kb_agent=build_kb_assistant(kb_model, kb_tools),
        history=HistoryStore(tmp_path / "history.db"),
        vault=vault,
        vault_name="test-vault",
    )

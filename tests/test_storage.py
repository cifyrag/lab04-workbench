"""Журнал запусків SQLite."""

import sqlite3

import pytest

from workbench.storage import HistoryStore


def test_history_summary_and_rating(tmp_path):
    store = HistoryStore(tmp_path / "h.db")
    a = store.add("team", "опис", "звіт", 5, 1000, 10.0, "approved")
    b = store.add("ask", "питання", "відповідь", 2, 300, 2.0)
    store.add("team", "опис 2", "звіт", 5, 900, 12.0, "approved")
    store.rate(a, 1)
    store.rate(b, 0)
    store.mark_saved(a, "Inbox/x.md")
    s = store.summary()
    assert s["runs"] == 3 and s["saved"] == 1 and s["tokens"] == 2200
    assert s["positive_share"] == 0.5  # запуск без оцінки не враховано
    assert store.get(a)["saved_path"] == "Inbox/x.md"
    assert len(store.list()) == 3


def test_history_rejects_bad_kind_and_rating(tmp_path):
    store = HistoryStore(tmp_path / "h.db")
    with pytest.raises(sqlite3.IntegrityError):
        store.add("delete", "x", "y", 0, 0, 0.0)
    run_id = store.add("ask", "x", "y", 0, 0, 0.0)
    with pytest.raises(sqlite3.IntegrityError):
        store.rate(run_id, 5)

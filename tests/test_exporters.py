"""Експортери артефактів: реєстр .csv, матриця STRIDE, нотатка в Inbox."""

import csv
import io
import json

import pytest

from app.nodes import merge_findings
from tests.fixtures import DFD, IDE, IDS, STR, plan
from workbench.exporters import save_to_vault, stride_matrix, to_csv, to_vault_note

THREATS, _ = merge_findings(STR["findings"] + IDE["findings"], DFD)
STATE = {"dfd": DFD, "threats": json.dumps(THREATS), "mitigation_plan": plan(IDS[:-1])}


def test_csv_has_one_row_per_threat_with_mitigation():
    rows = list(csv.DictReader(io.StringIO(to_csv(STATE))))
    assert [r["threat_id"] for r in rows] == IDS
    first = rows[0]
    assert first["target"] == "N1" and first["target_name"] == "Студент"
    assert first["mitigation"] == "контрзахід" and first["priority"] == "high"
    assert rows[-1]["mitigation"] == ""  # E-1 без контрзаходу видно в реєстрі
    assert next(r for r in rows if r["target"] == "F1")["crosses_boundary"] == "так"


def test_stride_matrix_element_by_category():
    matrix = {row["Елемент"].split()[0]: row for row in stride_matrix(STATE)}
    assert set(matrix) == {"N1", "N2", "N3", "F1", "F2"}
    assert matrix["F1"]["Tampering"] == "T-1" and matrix["F1"]["Denial of Service"] == "D-1"
    assert matrix["F2"]["Spoofing"] == ""


def test_save_to_vault_never_overwrites(tmp_path):
    note = to_vault_note("# Модель", "abc", 'Ім"я', "Опис")
    first = save_to_vault(tmp_path, note, "Модель загроз: магазин")
    second = save_to_vault(tmp_path, note, "Модель загроз: магазин")
    assert first.parent.name == "Inbox" and first != second
    assert second.name == "Модель загроз магазин (2).md"
    assert 'approved_by: "Ім\'я"' in first.read_text(encoding="utf-8")


def test_save_outside_vault_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        save_to_vault(tmp_path / "vault", "x", "t", folder="../outside")

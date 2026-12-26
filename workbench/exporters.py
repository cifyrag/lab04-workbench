"""Перетворення результатів команди на артефакти етапу тестування безпеки."""

import csv
import io
import json
import re
from datetime import date
from pathlib import Path

from app.schemas import STRIDE

CSV_FIELDS = [
    "threat_id",
    "category",
    "target",
    "target_name",
    "crosses_boundary",
    "description",
    "mitigation",
    "priority",
]


def threats_of(state: dict) -> list[dict]:
    threats = state.get("threats") or "[]"
    return json.loads(threats) if isinstance(threats, str) else list(threats)


def targets_of(dfd: dict) -> dict[str, dict]:
    """Id елемента або потоку -> назва і чи перетинає межу довіри."""
    found = {
        e["id"]: {"name": e.get("name", ""), "boundary": False} for e in dfd.get("elements", [])
    }
    for f in dfd.get("flows", []):
        found[f["id"]] = {
            "name": f"{f.get('source')} → {f.get('target')}: {f.get('data', '')}",
            "boundary": bool(f.get("crosses_boundary")),
        }
    return found


def threat_rows(state: dict) -> list[dict]:
    """Рядки реєстру загроз: загроза + ціль + контрзахід."""
    targets = targets_of(state.get("dfd") or {})
    plan = {
        m.get("threat_id"): m for m in (state.get("mitigation_plan") or {}).get("mitigations", [])
    }
    rows = []
    for t in threats_of(state):
        target = targets.get(t["target"], {"name": "", "boundary": False})
        m = plan.get(t["id"], {})
        rows.append(
            {
                "threat_id": t["id"],
                "category": t["category"],
                "target": t["target"],
                "target_name": target["name"],
                "crosses_boundary": "так" if target["boundary"] else "ні",
                "description": t.get("description", ""),
                "mitigation": m.get("control", ""),
                "priority": m.get("priority", ""),
            }
        )
    return rows


def to_csv(state: dict) -> str:
    """Реєстр загроз .csv для трекера задач або плану тестування безпеки."""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(threat_rows(state))
    return buffer.getvalue()


def stride_matrix(state: dict) -> list[dict]:
    """Матриця «елемент або потік × категорія STRIDE»: у клітинці — id загроз."""
    dfd = state.get("dfd") or {}
    targets = targets_of(dfd)
    threats = threats_of(state)
    rows = []
    for target_id, info in targets.items():
        row = {"Елемент": f"{target_id} {info['name']}"}
        for c in STRIDE:
            row[c] = ", ".join(
                t["id"] for t in threats if t["target"] == target_id and t["category"] == c
            )
        rows.append(row)
    return rows


def slugify(title: str) -> str:
    """Безпечне ім'я файла: літери (зокрема кирилиця), цифри, пробіли, дефіси."""
    cleaned = re.sub(r"[^\w\s-]", "", title, flags=re.UNICODE).strip()
    return re.sub(r"\s+", " ", cleaned)[:80] or "threat-model"


def to_vault_note(report: str, run_id: str, reviewer: str, request: str) -> str:
    safe_reviewer = reviewer.replace('"', "'")
    return (
        "---\n"
        "tags: [модель-загроз, generated, approved]\n"
        f'source: "workbench run {run_id}"\n'
        f'approved_by: "{safe_reviewer}"\n'
        f"updated: {date.today().isoformat()}\n"
        "---\n"
        f"**Опис системи:** {request}\n\n"
        f"{report}\n"
    )


def save_to_vault(vault: Path, note_text: str, title: str, folder: str = "Inbox") -> Path:
    """Пише нотатку лише в папку Inbox сховища і ніколи не перезаписує наявну."""
    target_dir = (vault / folder).resolve()
    if not target_dir.is_relative_to(vault.resolve()):
        raise ValueError("folder outside the vault")
    target_dir.mkdir(parents=True, exist_ok=True)
    base = slugify(title)
    path, n = target_dir / f"{base}.md", 2
    while path.exists():
        path, n = target_dir / f"{base} ({n}).md", n + 1
    path.write_text(note_text, encoding="utf-8")
    return path

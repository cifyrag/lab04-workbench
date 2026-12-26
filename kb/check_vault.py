"""Перевірка формату сховища за вимогами ЛР 2: python -m kb.check_vault

Не змінює нотатки, лише повідомляє про порушення.
"""

import re
import sys
from pathlib import Path

from .vault import WIKILINK, iter_notes

REQUIRED_PROPERTIES = ("tags", "source", "updated")
SECRET = re.compile(r"AIza[0-9A-Za-z_-]{20,}|sk-[A-Za-z0-9]{20,}|password\s*[:=]", re.IGNORECASE)
H2 = re.compile(r"^##\s+\S", re.MULTILINE)


def check_vault(vault: Path) -> tuple[list[str], dict]:
    notes = list(iter_notes(vault))
    problems: list[str] = []
    titles = {Path(n.path).stem.lower(): n.path for n in notes}
    linked_to: set[str] = set()
    for note in notes:
        for prop in REQUIRED_PROPERTIES:
            if not note.properties.get(prop, "").strip() or note.properties.get(prop) == "[]":
                problems.append(f"{note.path}: немає властивості '{prop}'")
        if len(H2.findall(note.body)) < 2:
            problems.append(f"{note.path}: менше двох розділів '##'")
        if not note.links:
            problems.append(f"{note.path}: немає жодного вікі-посилання")
        for m in WIKILINK.finditer(note.body):
            target = m.group(1).strip().split("/")[-1].lower()
            if target in titles:
                linked_to.add(titles[target])
            else:
                problems.append(f"{note.path}: посилання [[{m.group(1).strip()}]] веде на неіснуючу нотатку")
        if SECRET.search(note.body):
            problems.append(f"{note.path}: схоже на пароль або ключ")
    for note in notes:
        if not note.links and note.path not in linked_to:
            problems.append(f"{note.path}: ізольована нотатка в графі")
    folders = {Path(n.path).parent.as_posix() for n in notes} - {"."}
    stats = {"notes": len(notes), "folders": len(folders)}
    if len(notes) < 15:
        problems.append(f"нотаток {len(notes)}, потрібно щонайменше 15")
    if not 3 <= len(folders) <= 5:
        problems.append(f"папок з нотатками {len(folders)}, потрібно 3-5")
    return problems, stats


def main() -> None:
    from .config import load_config

    problems, stats = check_vault(load_config().vault_path)
    print(f"notes: {stats['notes']}, folders: {stats['folders']}")
    for p in problems:
        print(f"  - {p}")
    print("OK" if not problems else f"problems: {len(problems)}")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()

"""System Usability Scale (Brooke, 1996): 10 тверджень, відповіді 1-5.

uv run python -m eval.sus eval/sus_responses.csv
CSV: respondent,q1,...,q10
"""

import csv
import statistics
import sys


def sus_score(answers: list[int]) -> float:
    """Непарні твердження позитивні (відповідь - 1), парні негативні (5 - відповідь)."""
    if len(answers) != 10 or not all(1 <= a <= 5 for a in answers):
        raise ValueError("SUS needs 10 answers in range 1..5")
    total = sum(a - 1 if i % 2 == 0 else 5 - a for i, a in enumerate(answers))
    return total * 2.5


def main(path: str) -> None:
    scores = {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        for i, row in enumerate(csv.DictReader(f), 2):
            key = (row.get("respondent") or "").strip()
            if not key or key in scores:
                raise ValueError(f"Рядок {i}. Потрібен унікальний код учасника.")
            try:
                scores[key] = sus_score([int(row[f"q{j}"]) for j in range(1, 11)])
            except (TypeError, KeyError, ValueError) as exc:
                raise ValueError(f"{key}. Заповніть усі 10 відповідей цілими числами 1–5.") from exc
    if len(scores) < 3:
        raise ValueError("Потрібні відповіді щонайменше трьох різних учасників.")
    for key, score in scores.items():
        print(f"{key}: {score:.1f}")
    print(f"SUS mean = {statistics.mean(scores.values()):.1f}, n = {len(scores)}")


if __name__ == "__main__":
    try:
        main(sys.argv[1] if len(sys.argv) > 1 else "eval/sus_responses.csv")
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))

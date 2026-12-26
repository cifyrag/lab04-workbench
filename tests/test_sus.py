"""Обчислення SUS."""

import pytest

from eval.sus import sus_score


def test_sus_score_bounds_and_example():
    assert sus_score([5, 1] * 5) == 100.0
    assert sus_score([1, 5] * 5) == 0.0
    assert sus_score([4, 2] * 5) == 75.0  # контрольне запитання МВ


def test_sus_rejects_bad_answers():
    with pytest.raises(ValueError):
        sus_score([3] * 9)
    with pytest.raises(ValueError):
        sus_score([0] + [3] * 9)


def test_incomplete_or_duplicate_survey(tmp_path):
    from eval.sus import main
    path = tmp_path / "test.csv"
    header = "respondent," + ",".join(f"q{i}" for i in range(1, 11)) + "\n"
    for ids in (["a"], ["a", "b", "a"]):
        path.write_text(header + "".join(key + ",3" * 10 + "\n" for key in ids))
        with pytest.raises(ValueError):
            main(str(path))

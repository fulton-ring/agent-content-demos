"""The number check is what makes a drafted summary safe to send, so test that it catches the failures it is for."""

from report import Metric, unsupported_numbers

METRICS = [
    Metric(id="inspections", label="Roadside inspections", definition="Inspections in the month", this_month=60,
           last_month=64),
    Metric(id="oos_rate", label="Vehicle out-of-service rate", definition="Level 1, 2, 5 or 6", unit="%",
           this_month=26.7, last_month=25.8, benchmark=24.5),
]  # fmt: skip


def summary(text: str, ids: list[str]) -> dict:
    return {"headline": "Inspections fell.", "points": [{"metric_ids": ids, "text": text}], "flag_notes": []}


def test_given_numbers_pass() -> None:
    s = summary("Inspections fell by 4 (6.2%) to 60; the rate rose 0.9 points to 26.7%.", ["inspections", "oos_rate"])
    assert unsupported_numbers(s, METRICS, [], "November 2026") == []


def test_invented_number_fails() -> None:
    s = summary("Inspections fell to 58.", ["inspections"])
    assert unsupported_numbers(s, METRICS, [], "November 2026") == ["58"]


def test_right_number_on_wrong_metric_fails() -> None:
    s = summary("Inspections were 26.7.", ["inspections"])
    assert unsupported_numbers(s, METRICS, [], "November 2026") == ["26.7"]


def test_numbers_from_flags_and_labels_pass() -> None:
    s = summary("Level 1, 2, 5 or 6 inspections: 52 in the snapshot.", ["oos_rate"])
    assert unsupported_numbers(s, METRICS, ["The snapshot has 52."], "November 2026") == []

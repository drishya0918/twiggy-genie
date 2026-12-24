from __future__ import annotations

from twiggy_evals.cases import load_samples
from twiggy_evals.oracle import Oracle
from twiggy_evals.report import build, compare, markdown, percentile
from twiggy_evals.transcript import Transcript, TurnLog


def test_percentiles_are_real_observations() -> None:
    values = [float(n) for n in range(1, 41)]
    assert (percentile(values, 50), percentile(values, 95)) == (20.0, 38.0)
    assert percentile([7.0], 95) == 7.0


def test_the_report_shows_failures_and_hides_meaningless_replay_timings() -> None:
    case, run = load_samples()[0], Transcript(case_id="S01", crashed="boom")
    verdict = Oracle().judge(case, run)
    report = build("T", "m", "sim", [(case, run, verdict)], replayed=True)
    text = markdown(report)
    assert "0 of 1" in text
    assert "crashed: boom" in text
    assert report.turn_p50 is None
    assert "Cost" not in text


def test_models_are_compared_side_by_side() -> None:
    case = load_samples()[0]
    turn = TurnLog(text="hi", reply="ok", seconds=1.5, first_word_seconds=1.0)
    run = Transcript(case_id="S01", turns=[turn], cost_usd=0.0002)
    rows = [(case, run, Oracle().judge(case, run))]
    text = compare([build("T", m, "sim", rows, replayed=False) for m in ("big", "small")])
    assert text.count("1.5 s / 1.5 s | $0.20") == 2
    assert "`small`" in text

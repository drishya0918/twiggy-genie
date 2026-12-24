from __future__ import annotations

from twiggy_evals.cases import load_samples
from twiggy_evals.oracle import Oracle
from twiggy_evals.report import build, markdown, percentile
from twiggy_evals.transcript import Transcript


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

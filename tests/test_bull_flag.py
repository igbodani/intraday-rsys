"""Positive and negative controls for the regular-hours momentum study."""

import gzip
import json
from dataclasses import replace
from decimal import Decimal as D

import pytest
from test_intrabar_tape import ROOT, acquire, config

from rsys.application.experiment_config import validate_experiment
from rsys.application.intrabar import plan_trade_tapes
from rsys.cli import main
from rsys.strategies.models import BullFlagConfig, CompletedBar
from rsys.strategies.momentum import BullFlagStrategy


def bar(i, opening, high, low, close, volume):
    return CompletedBar(
        i * 60_000, (i + 1) * 60_000, *map(D, (opening, high, low, close, volume))
    )


advance = [bar(0, 100, 102, 100, 102, 120), bar(1, 102, 105, 102, 105, 80)]
dip = bar(2, 105, 105, 103, 104, 60)
recovery = bar(3, 104, "105.02", 103, "105.02", 10)


def armed(history):
    strategy = BullFlagStrategy(
        "AAA", BullFlagConfig(D(".02"), D(".5"), 1, D(".01"), D(2))
    )
    for b in history:
        strategy.on_completed_bar(b, is_candidate=False)
    return strategy


def test_confirm_then_fill_based_target_and_invalidation():
    s = armed([*advance, dip])
    assert s.trigger == D("105.01")
    assert s.preview(replace(recovery, close=s.trigger), D(104), 1) is None
    proposal = s.preview(recovery, s.trigger, 2)
    assert (proposal.signal_price, proposal.stop) == (D("105.02"), D("102.99"))
    assert s.preview(recovery, D(104), 3) is None
    assert s.on_filled(D("105.10")) == D("109.32")
    s.on_position_closed()
    assert s.preview(recovery, D(104), 4) is None
    s = armed([*advance, dip])
    assert s.preview(replace(recovery, low=D("102.99")), D(104), 5) is None
    assert s.preview(recovery, D(104), 6) is None


@pytest.mark.parametrize(
    "history",
    [
        [advance[0], dip],
        [*advance, replace(dip, volume=D(100))],
        [*advance, replace(dip, low=D("102.49"))],
        [*advance, replace(dip, close=D(105))],
        [replace(advance[0], open=D(102)), advance[1], dip],
        [*advance, replace(dip, bar_start_ms=240000)],
    ],
)
def test_incomplete_deep_loud_or_disconnected_patterns_do_not_signal(history):
    assert armed(history).preview(recovery, D(104), 1) is None


def test_2016_plan_stays_inside_archive_and_uses_identical_inputs():
    path = ROOT / "configs/momentum-2016"
    base = json.loads((path / "account.json").read_bytes())
    plan = json.loads((path / "study.json").read_bytes())
    _, arms = validate_experiment(plan, base, [], None)
    days, history, requests = plan_trade_tapes(base, [], replay=True)
    assert len(arms) == 6 and len(days) == 250 and len(requests) == 252
    assert [str(d) for d in history[days[0]]] == ["2016-01-05", "2016-01-04"]
    assert max(requests).year == min(requests).year == 2016
    assert all(
        {k: v for k, v in arm.config.items() if k != "strategy"}
        == {k: v for k, v in base.items() if k != "strategy"}
        for arm in arms
    )
    base["strategy"] = arms[-1].config["strategy"]
    base["strategy"]["strategy_config"]["max_giveback_fraction"] = "1.01"
    with pytest.raises(ValueError, match="max_giveback"):
        plan_trade_tapes(base, [], replay=True)


def tape(request, *, future_price="102.50", high_volume=False):
    symbol = request["symbols"]
    day = request["start"][:10]
    series = [
        ("30:00", "100", 100),
        ("30:59", "102", 100),
        ("31:00", "102", 100),
        ("31:59", "105", 100),
        ("32:00", "105", 30),
        ("32:30", "103", 30),
        ("32:59", "104", 30),
        ("33:00", "105.01", 20),
        ("33:01", "105.02", 20),
        ("33:02", "105.10", 20),
        ("33:03", future_price, 20),
    ]
    if day.endswith("11"):
        series = [("30:00", "100", 100)]
    return {
        "trades": {
            symbol: [
                {
                    "t": f"{day}T13:{stamp}Z",
                    "p": price,
                    "s": size * (10 if high_volume and day.endswith("12") else 1),
                    "i": i,
                    "x": "V",
                    "z": "C",
                    "c": ["@"],
                }
                for i, (stamp, price, size) in enumerate(series)
            ]
        },
        "next_page_token": None,
    }


def test_public_study_rank_gate_later_trade_and_no_future_leakage(tmp_path, capsys):
    base = config(tmp_path)
    base["strategy"]["strategy_config"] = {}
    base["scanner"]["top_n"] = 1
    plan = json.loads((ROOT / "configs/momentum-2016/study.json").read_bytes())
    plan["trade_pins"] = "pins.json"

    def run(name, leader, future):
        folder = tmp_path / name
        folder.mkdir()
        pins = acquire(
            base,
            folder,
            lambda q: tape(q, future_price=future, high_volume=q["symbols"] == leader),
        )
        (folder / "pins.json").write_bytes(pins.read_bytes())
        (folder / "account.json").write_text(json.dumps(base))
        (folder / "study.json").write_text(json.dumps(plan))
        assert (
            main(
                [
                    "experiment",
                    "--plan",
                    str(folder / "study.json"),
                    "--out",
                    str(folder),
                    "--progress",
                ]
            )
            == 0
        )
        out = capsys.readouterr().out
        assert "Strategy 6/6: bull_flag" in out and "session 1/1" in out
        assert out.count("Preparing scanner history | complete") == 6
        assert out.count("Replaying trades | complete") == 6
        result = json.loads(
            next(folder.glob("experiments/*/experiment.json")).read_bytes()
        )
        arm = result["arms"][-1]
        assert all(a["state"] == "success" for a in result["arms"])
        assert arm["scorecard"]["metrics"]["completed_trades"] == 1
        with gzip.open(arm["trace"], "rt") as stream:
            return [json.loads(line) for line in stream]

    events = run("base", "AAA", "102.5")
    (signal,) = [e for e in events if e.get("signals")]
    buysell = [e for e in events if e["kind"] == "fill"]
    assert signal["accepted"] == signal["top"] == ["AAA"]
    assert signal["signals"][0]["stop"] == "102.99"
    assert buysell[0]["available_at_ns"] > signal["available_at_ns"]
    assert len(buysell) == 2 and buysell[1]["reason"] == "STOP_TRADE"
    prefix = lambda rows: [
        e for e in rows if e["available_at_ns"] <= signal["available_at_ns"]
    ]
    assert prefix(run("future", "AAA", "101")) == prefix(events)
    alt = run("leader", "BBB", "102.5")
    assert [e["accepted"] for e in alt if e.get("signals")] == [["BBB"]]

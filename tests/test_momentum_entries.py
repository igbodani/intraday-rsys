"""Scanner-gated, intraminute momentum entries and their public experiment path."""

import gzip
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from test_intrabar_tape import ROOT, acquire, config, market, replay

from rsys.application.intrabar import plan_trade_tapes
from rsys.cli import main
from rsys.data.alpaca import AlpacaTradesClient
from rsys.strategies.models import CompletedBar, MomentumConfig, MomentumEntry
from rsys.strategies.momentum import RollingMomentumStrategy


def bar(minute, close, high=None, low=None):
    price = Decimal(close)
    return CompletedBar(
        minute * 60_000,
        (minute + 1) * 60_000,
        price,
        Decimal(high or close),
        Decimal(low or close),
        price,
        Decimal(100),
    )


def rule(kind):
    return RollingMomentumStrategy(
        "AAA", kind, MomentumConfig(2, 1, Decimal(".01"), Decimal(2))
    )


@pytest.mark.parametrize(
    ("kind", "level"),
    [
        (MomentumEntry.RANGE, Decimal("12.01")),
        (MomentumEntry.AVERAGE, Decimal("10.51")),
    ],
)
def test_levels_use_completed_history_equality_and_rearm(kind, level):
    strategy = rule(kind)
    for minute, b in enumerate([bar(0, "8"), bar(1, "10", "12", "9"), bar(2, "11")]):
        strategy.on_completed_bar(b, is_candidate=False)
        if minute == 0:
            assert strategy.preview(bar(1, "30"), Decimal(8), 1) is None
    assert strategy.trigger == level  # preceding mean was (8+10)/2=9
    assert strategy.preview(bar(3, level), Decimal(10), 2) is None
    jumped = bar(3, level + Decimal(".01"), "99", "1")
    proposal = strategy.preview(jumped, level, 3)
    assert (proposal.strategy_id, proposal.signal_price, proposal.stop) == (
        kind.value,
        jumped.close,
        9,
    )
    assert strategy.preview(jumped, level, 4) is None  # pending
    strategy.on_rejected_or_expired()
    assert strategy.preview(jumped, jumped.close, 5) is None  # no new crossing
    assert strategy.preview(jumped, level, 6)
    assert strategy.on_filled(Decimal("13.01")) == Decimal("21.03")
    strategy.on_position_closed()
    assert strategy.preview(jumped, level, 7) is None


@pytest.mark.parametrize("kind", list(MomentumEntry))
def test_gap_removes_old_levels_and_requires_consecutive_history(kind):
    s = rule(kind)
    for i, price in enumerate(["8", "10", "12"]):
        s.on_completed_bar(bar(i, price), is_candidate=False)
    s.on_missing_minute(180_000, known=True)
    assert s.preview(bar(4, "20"), Decimal(10), 1) is None
    s.on_completed_bar(bar(4, "10"), is_candidate=False)
    s.on_completed_bar(bar(5, "11"), is_candidate=False)
    if kind == MomentumEntry.AVERAGE:
        assert s.trigger is None
        s.on_completed_bar(bar(6, "12"), is_candidate=False)
    assert s.trigger is not None


def test_falling_or_flat_average_cannot_signal():
    s = rule(MomentumEntry.AVERAGE)
    for minute, price in enumerate(["12", "11", "10", "11"]):
        s.on_completed_bar(bar(minute, price), is_candidate=False)
        assert s.preview(bar(minute + 1, "20"), Decimal(9), minute) is None


def sample_tape(params, *, leader="AAA", future_price="9", high="11"):
    if date.fromisoformat(params["start"][:10]).day == 11:
        return market(params)
    symbol = params["symbols"]
    weight = 10 if symbol == leader else 1
    prints = []

    def add(minute, second, price, size):
        prints.append(
            {
                "t": f"2024-09-12T13:{minute:02}:{second}Z",
                "p": price,
                "s": size,
                "i": len(prints),
                "x": "V",
                "c": ["@"],
                "z": "C",
            }
        )

    add(30, "00.100", "9", weight)
    for minute in range(31, 36):
        add(minute, "00.100", "10", weight)
        add(minute, "30.100", high if minute == 33 else "11", weight)
        add(minute, "55.100", "11", weight)
    add(36, "00.100", "11.01", weight)
    add(36, "00.500", "11.02", weight)
    add(36, "01.100", "11.03", weight)
    add(36, "02.100", "11.03", 1 if symbol == leader else 10000)
    add(36, "03.100", future_price, 1)
    return {"trades": {symbol: prints}, "next_page_token": None}


def spec(kind):
    return {
        "strategy": kind.value,
        "strategy_config": {
            "lookback_bars": 5,
            "buffer_ticks": 1,
            "tick": "0.01",
            "target_r": "2",
        },
    }


@pytest.mark.parametrize("kind", list(MomentumEntry))
def test_scanner_selects_who_can_signal_and_exit_survives_reranking(tmp_path, kind):
    cfg = config(tmp_path)
    cfg["strategy"] = spec(kind)

    def observe(**overrides):
        pins = acquire(cfg, tmp_path, lambda req: sample_tape(req, **overrides))
        return replay(cfg, tmp_path, pins)[0]

    events = observe()
    (signal,) = [e for e in events if e.get("signals")]
    assert signal["top"] == signal["accepted"] == ["AAA"]
    assert signal["signals"][0]["signal_price"] == "11.02"
    assert signal["signals"][0]["scanner_rank"] == 1
    assert Decimal(signal["scanner"]["AAA"]["prior_mean_volume"]) == 1022
    assert Decimal(signal["scanner"]["AAA"]["rvol"]) == Decimal(180) / 1022
    assert signal["kind"] == "trade_batch"
    buys, sells = [e for e in events if e["kind"] == "fill"]
    assert buys["symbol"] == sells["symbol"] == "AAA"
    assert buys["available_at_ns"] > signal["available_at_ns"]
    assert sells["reason"] == "STOP_TRADE"
    assert next(
        e["top"]
        for e in events
        if e["kind"] == "trade_batch"
        and e["available_at_ns"] == sells["available_at_ns"]
    ) == ["BBB"]

    def prefix(rows):
        return [e for e in rows if e["available_at_ns"] <= signal["available_at_ns"]]

    assert prefix(observe(future_price="8")) == prefix(events)
    (swapped,) = [e for e in observe(leader="BBB") if e.get("signals")]
    assert swapped["top"] == swapped["accepted"] == ["BBB"]


def test_old_high_changes_the_breakout_but_not_the_close_average(tmp_path):
    cfg = config(tmp_path)
    pins = acquire(cfg, tmp_path, lambda req: sample_tape(req, high="13"))
    for kind in MomentumEntry:
        cfg["strategy"] = spec(kind)
        events, _, _ = replay(cfg, tmp_path, pins)
        accepted = [e["accepted"] for e in events if e.get("accepted")]
        assert accepted == ([] if kind == MomentumEntry.RANGE else [["AAA"]])


def test_four_arm_public_experiment_on_same_pins(tmp_path, monkeypatch):
    cfg = config(tmp_path)
    pins = acquire(cfg, tmp_path, sample_tape)
    monkeypatch.setattr(
        AlpacaTradesClient,
        "pages",
        lambda *_: pytest.fail("unexpected network during experiment"),
    )
    (tmp_path / "pilot.local.json").write_text(json.dumps(cfg))
    plan = json.loads((ROOT / "configs/experiment.momentum.example.json").read_bytes())
    plan["trade_pins"] = str(pins)
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan))
    out = tmp_path / "study"
    assert main(["experiment", "--plan", str(path), "--out", str(out)]) == 0
    result = json.loads(
        next((out / "experiments").glob("*/experiment.json")).read_bytes()
    )
    assert [a["name"] for a in result["arms"]] == [
        "baseline",
        "vwap",
        "rolling_high",
        "rising_average",
    ]
    for arm in result["arms"]:
        assert arm["scorecard"]["status"] == "available"
        assert json.loads(
            (Path(arm["manifest"]).parent / "pins.json").read_bytes()
        ) == json.loads(pins.read_bytes())
        assert (
            arm["config"]["scanner"] == cfg["scanner"]
            and arm["config"]["account"] == cfg["account"]
        )
    for arm in result["arms"][2:]:
        assert arm["scorecard"]["metrics"]["completed_trades"] == 1
        with gzip.open(arm["trace"], "rt") as stream:
            signals = [
                s for line in stream for s in json.loads(line).get("signals", [])
            ]
        assert [s["strategy_id"] for s in signals] == [
            arm["config"]["strategy"]["strategy"]
        ]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("lookback_bars", 1),
        ("lookback_bars", True),
        ("buffer_ticks", -1),
        ("tick", "NaN"),
        ("target_r", "0"),
        ("typo", 2),
        ("lookback_bars", None),
    ],
)
def test_invalid_or_missing_settings_rejected_at_planning(tmp_path, field, value):
    cfg = config(tmp_path)
    cfg["strategy"] = spec(MomentumEntry.RANGE)
    options = cfg["strategy"]["strategy_config"]
    if value is None:
        del options[field]
    else:
        options[field] = value
    with pytest.raises(ValueError):
        plan_trade_tapes(cfg, [], replay=True)

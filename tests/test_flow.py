import gzip
import json
from decimal import Decimal

import pytest
from test_intrabar_tape import acquire, config
from test_momentum_entries import bar, rule

from rsys.application.flow import FlowOptions
from rsys.application.intrabar import run_tape_command
from rsys.cli.commands import _flow_options, build_parser
from rsys.strategies.explain import explain
from rsys.strategies.models import MomentumEntry


def run(tmp_path, mode, capital="1000"):
    cfg = config(tmp_path)
    cfg["account"]["initial_cash"] = capital
    return run_tape_command(
        cfg,
        tmp_path / "out",
        acquire=False,
        pins_path=acquire(cfg, tmp_path),
        flow_mode=mode,
    )


def rows(path):
    with gzip.open(path, "rt") if path.suffix == ".gz" else path.open() as f:
        return [json.loads(line) for line in f]


def test_journals_and_links(tmp_path):
    p = run(tmp_path, "detailed")
    d = p / "logs"
    for name in ("orders", "positions", "scanner", "proposals", "evaluations"):
        assert rows(d / (name + ".jsonl.gz"))
    assert rows(d / "application.log")
    assert not rows(d / "errors.log")
    history = rows(p / "flow.jsonl")
    events = {r["event"]: r for r in history}
    assert (
        len(
            {
                events[k]["proposal_id"]
                for k in [
                    "proposal",
                    "pending",
                    "risk",
                    "entry_attempt",
                    "FILLED",
                    "EXIT",
                ]
            }
        )
        == 1
    )
    assert events["pending"]["order_id"] == events["EXIT"]["order_id"]
    assert events["FILLED"]["position_id"] == events["EXIT"]["position_id"]
    assert any(r.get("failed") for r in history)
    assert any(r.get("signal") is True and not r["failed"] for r in history)
    assert events["minute"]["realized"] == events["EXIT"]["fill"]["net_pnl"]
    assert events["risk"]["checks"]["fill_recheck"] == "PASS"


def test_cash_failure(tmp_path):
    p = run(tmp_path, "normal", "1")
    history = rows(p / "flow.jsonl")
    assert next(r for r in history if r["event"] == "risk")["checks"]["cash"] == "FAIL"
    assert any(r["event"] == "rejected" and r["reason"] for r in history)
    assert not any(r["event"] == "FILLED" for r in history)


def test_error_log(tmp_path):
    with pytest.raises(FileNotFoundError):
        run_tape_command(
            config(tmp_path),
            tmp_path / "out",
            acquire=False,
            pins_path=tmp_path / "missing",
            flow_mode="normal",
        )
    assert rows(next(tmp_path.rglob("errors.log")))[0]["error"] == "FileNotFoundError"


def test_dashboard(tmp_path, capsys, monkeypatch):
    import sys

    monkeypatch.setattr(sys.stderr, "isatty", lambda: True)
    runpath = run(tmp_path, FlowOptions("dashboard", refresh=0.000001))
    screen = capsys.readouterr().err
    assert screen.count("\033[H") > 2
    for word in (
        "SCANNER",
        "PENDING",
        "POSITIONS",
        "RECENT ACTIVITY",
        "STRATEGY",
        "AAA",
        "FINISH",
        "RAM",
        "CPU",
        "ETA",
        "open P&L",
    ):
        assert word in screen
    m = rows(runpath / "logs/performance.jsonl")[-1]
    assert m["speed"] > 0 and m["cpu_pct"] >= 0 and m["eta_s"] == 0
    assert m["memory_mb"] is None or m["memory_mb"] > 0
    assert {"strategy", "ranking", "execution", "logging", "loading"} <= m[
        "stage_seconds"
    ].keys()


def test_cli_filters(tmp_path, capsys):
    parser = build_parser()
    args = ["trade-backtest", "--config", "cfg", "--pins", "pins", "--out", "out"]
    with pytest.raises(SystemExit):
        parser.parse_args([*args, "--dashboard-refresh", "0"])
    capsys.readouterr()
    opts = _flow_options(
        parser.parse_args(
            [
                *args,
                "--log-symbol",
                "aaa",
                "--log-strategy",
                "orb_forming_cross_v1",
                "--log-event",
                "filled",
            ]
        )
    )
    path = run(tmp_path, opts)
    text = capsys.readouterr().err
    assert "FILLED AAA" in text and "EXIT" not in text
    assert any(r["event"] == "EXIT" for r in rows(path / "flow.jsonl"))
    assert _flow_options(parser.parse_args([*args, "--dashboard"])).mode == "dashboard"


@pytest.mark.parametrize("kind", list(MomentumEntry))
def test_momentum_explanations(kind):
    st = rule(kind)
    for i, price in enumerate(["8", "10", "12"]):
        st.on_completed_bar(bar(i, price), is_candidate=False)
    b = bar(3, "14")
    checks, _ = explain(st, b, Decimal(10), 240000)
    assert all(checks.values())
    assert st.preview(b, Decimal(10), 1)


def test_flag_support_and_recovery():
    from dataclasses import replace

    from test_bull_flag import advance, armed, dip, recovery

    st = armed([*advance, dip])
    held, _ = explain(st, recovery, Decimal(104), 1)
    assert all(held.values())
    lost, _ = explain(st, replace(recovery, low=Decimal(102)), Decimal(104), 1)
    assert not lost["support_held"]
    assert st.preview(recovery, Decimal(104), 1)


def test_combined_dashboard(tmp_path, capsys):
    from test_intrabar_tape import ROOT
    from test_momentum_entries import sample_tape

    from rsys.cli import main

    cfg = config(tmp_path)
    pins = acquire(cfg, tmp_path, sample_tape)
    (tmp_path / "pilot.local.json").write_text(json.dumps(cfg))
    plan = json.loads((ROOT / "configs/experiment.momentum.example.json").read_bytes())
    plan["trade_pins"] = str(pins)
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan))
    assert (
        main(
            [
                "experiment",
                "--plan",
                str(path),
                "--out",
                str(tmp_path / "study"),
                "--dashboard",
            ]
        )
        == 0
    )
    screen = capsys.readouterr().err.split("STRATEGY |")[-1]
    for arm in ("baseline", "rolling_high", "rising_average", "vwap"):
        assert arm + " |" in screen
    assert len(list((tmp_path / "study").rglob("flow.jsonl"))) == 4


def test_pending_lifetime_and_cancellation(tmp_path):
    cfg = config(tmp_path)
    cfg["account"]["execution"]["decision_latency_ms"] = 5000
    p = run_tape_command(
        cfg,
        tmp_path / "out",
        acquire=False,
        pins_path=acquire(cfg, tmp_path),
        flow_mode="detailed",
    )
    history = rows(p / "flow.jsonl")
    events = {r["event"]: r for r in history}
    assert events["waiting"]["reason"] == "latency"
    assert events["pending"]["order_id"] == events["cancel"]["order_id"]
    assert events["cancel"]["fill"]["reason"]
    assert "FILLED" not in events
    assert Decimal(events["finish"]["cash"]) == 1000


def test_live_position_and_profit(tmp_path):
    from test_intrabar_tape import market

    cfg = config(tmp_path)

    def delayed(params):
        data = market(params)
        if params["start"].startswith("2024-09-12"):
            data["trades"][params["symbols"]][-1]["t"] = "2024-09-12T13:33:05Z"
        return data

    p = run_tape_command(
        cfg,
        tmp_path / "out",
        acquire=False,
        pins_path=acquire(cfg, tmp_path, delayed),
        flow_mode="normal",
    )
    history = rows(p / "logs/positions.jsonl.gz")
    snapshot = next(r for r in history if r.get("positions"))
    pos = snapshot["positions"]["AAA"]
    assert Decimal(pos["unrealized"]) == Decimal(pos["mark"]) * Decimal(
        pos["quantity"]
    ) - Decimal(pos["basis"])
    assert (
        snapshot["links"]["AAA"]["position_id"]
        == next(r for r in history if r["event"] == "EXIT")["position_id"]
    )

"""Run the predeclared six-strategy study using the user's completed SIP archive."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from rsys.application.intrabar import plan_trade_tapes
from rsys.cli import main as rsys
from rsys.research.diagnostics import atomic_write_json

TEMPLATE = Path(__file__).resolve().parents[1] / "configs" / "momentum-2016"


def prepare(work, window):
    folder = work / window
    folder.mkdir(parents=True, exist_ok=True)
    config = json.loads((TEMPLATE / "account.json").read_bytes())
    plan = json.loads((TEMPLATE / "study.json").read_bytes())
    if window == "pilot":
        del config["date_range"]
        config["sessions"] = ["2016-01-06"]
        plan["study_id"] = "regular_momentum_2016_pilot_v1"
    days, _, requests = plan_trade_tapes(config, [], replay=True)
    for name, content in (("account.json", config), ("study.json", plan)):
        path = folder / name
        if path.exists() and json.loads(path.read_bytes()) != content:
            raise ValueError(f"Different study settings already exist at {path}")
        atomic_write_json(path, content)
    print(
        f"{len(days)} replay session(s), {len(requests)} including scanner history. "
        f"Symbols: {', '.join(config['symbols'])}. Six strategies. Output: {folder}",
        flush=True,
    )
    return folder


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("window", choices=("pilot", "year"))
    parser.add_argument("--root", type=Path, required=True, help="Existing SIP archive")
    parser.add_argument(
        "--archive-script",
        type=Path,
        required=True,
        help="Original archive_sip_years.py",
    )
    args = parser.parse_args()
    root = args.root.resolve()
    report = root / "2016" / "year.json"
    if not report.is_file() or not json.loads(report.read_bytes()).get(
        "verified_at_utc"
    ):
        parser.error(f"Expected a completed and verified annual archive at {report}")
    if not args.archive_script.is_file():
        parser.error(f"Archive exporter not found at {args.archive_script}")
    work = root / "rsys-research" / "momentum-2016-v1"
    folder = prepare(work, args.window)
    print("Exporting the selected trades from the local archive.", flush=True)
    export = subprocess.run(
        [
            sys.executable,
            "-u",
            str(args.archive_script.resolve()),
            "export",
            "--root",
            str(root),
            "--config",
            str(folder / "account.json"),
            "--pins",
            str(folder / "pins.json"),
        ],
        check=False,
    )
    if export.returncode:
        return export.returncode
    return rsys(
        [
            "experiment",
            "--plan",
            str(folder / "study.json"),
            "--out",
            str(folder / "results"),
            "--progress",
        ]
    )


if __name__ == "__main__":
    raise SystemExit(main())

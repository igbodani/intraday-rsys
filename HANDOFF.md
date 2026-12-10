# Intraday research system handoff · December 9, 2026

**Start here.** This project tests whether an intraday momentum strategy would have signaled, bought and sold using information available at each replayed instant. It reuses locally archived Alpaca trades. The three-stock annual experiment finished. The one-day, full-archive top-20 experiment has **no confirmed result yet**. Check its existing records before launching anything.

## Source and local materials

| Reference | Purpose |
|---|---|
| `igbodani/intraday-rsys`, branch `docs/2016-research-handoff` | This handoff and a snapshot of the logging-enabled source |
| `feat/intrabar-replay-progress` at `7397a44` | Adds ten-second console progress during history loading, session loading and trade replay |
| `feat/2016-momentum-study` at `eb8365a` | Working six-strategy study and fix for SIP venues reusing trade numbers. The wide run started on this version |
| `develop` at `6561842` when checked | Separate development reference. Use the study or handoff branch to reproduce this workflow |
| Original Windows checkout | `$env:USERPROFILE\OneDrive\Desktop\Projects\intraday-rsys`. Holds the working Python environment, original downloader and private local settings |
| Study checkout | Sibling folder `rsys-study-2016`. Last reported checkout was restored to `eb8365a` |
| Archive root | `$env:USERPROFILE\Documents`. Keep `catalog.sqlite`, year folders, compressed packets and annual verification files together |
| Private handoff companion | Includes the standalone archive/export script, top-20 launcher, earlier top-10 kit and the three available experiment records. The two 2016 reports and JSON results match their saved manifests. Original paths inside results refer to the machine that ran them |

A clone retains Git history; a source ZIP contains the tracked files at one revision. Keep credentials in the local checkout's private `.env`. Raw trades, working caches, per-strategy event journals, trial database and local credentials remain on the owner's machine. The shared reports alone cannot recreate individual fills without the corresponding archive, pins and journals.

## What happened with the wide run

- The owner reported the 2016 regular-hours SIP archive complete. The fixed list contained 14,425 tickers. It reflects a later list, so historical listings and stocks that subsequently disappeared are a source of bias.
- The top-20 launcher considered the archived list for **January 6 only**. Its provider-based corporate-action review covered January 4–6 and excluded 53 names. January 4 and 5 supplied history. The exporter finished **43,116 stock-days**, or 14,372 tickers × 3 dates, and wrote `pins.json`.
- The last recorded experiment state showed the 15-minute baseline running and five strategies waiting. Windows had shown about 22 GB of memory and nearly one CPU core in use. A later attempt to inspect the old process ID failed. Neither the old CPU reading nor a saved “running” label establishes current status. There is no submitted wide-run profit figure.
- The study checkout briefly switched to the logging commit and was restored. The experiment checks code identity between strategies. Inspect final status and errors before using the results. Preserve interrupted trials.
- The 2017 download was started separately. Its completion has not been verified. The top-20 helper's January review does not cover an all-symbol annual replay.

## First action on Windows · read-only status

Run from any PowerShell window. This discovers the process again and reads the newest saved attempt.

```powershell
$archive = Join-Path $env:USERPROFILE 'Documents'
$wide = Join-Path $archive 'rsys-research\scanner-top20-20160106-v1\archive'
Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
    Where-Object { $_.CommandLine -like '*run_archive_top20.py*' } |
    Select-Object ProcessId, CreationDate
$attempt = Get-ChildItem "$wide\results\experiments\*\experiment.json" -File |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1
if ($attempt) {
    $run = Get-Content $attempt.FullName -Raw | ConvertFrom-Json
    $run.arms | Format-Table name, state, error -AutoSize
    Get-ChildItem $attempt.DirectoryName -Filter manifest.json
}
Get-Content "$archive\top20-2016-01-06.log" -Tail 15 -ErrorAction SilentlyContinue
```

A final success manifest and matching experiment/report confirm completion. If an error is recorded, inspect the child attempt's manifest and diagnostics. If the worker is gone and only “running” remains, treat the attempt as unresolved. If the worker exists, leave its checkout alone. For a live sample, use `uvx py-spy dump --pid <current-worker-ID>`. Every repeat counts toward the registered study budget. Keep existing attempts and pins.

## What the simulator does

| Step | Code to start with | What it contributes |
|---|---|---|
| Download once | Companion `archive_sip_years.py`; `src/rsys/data/` | Year-by-year compressed trade pages, catalog, verification and export of pinned replay inputs |
| Define comparison | `configs/momentum-2016/account.json`, `study.json`, `scripts/backtest_2016.py` | Date range, stock list, cash, risk, costs, strategy settings and six trials |
| Start the run | `src/rsys/cli/commands.py`, `application/experiment.py` under `src/rsys/` | Validates plans, freezes inputs, registers trials, runs each strategy and saves results |
| Replay and rank | `application/intrabar.py`, `execution/intrabar.py`, `strategies/intrabar.py`, `strategies/scanner.py` | Merges symbols by trade time, applies trades sharing an instant, builds the open minute, closes finished minutes and updates the shortlist |
| Propose and trade | `strategies/{orb,vwap,momentum}.py`, `account/`, `execution/{trade,trade_adapter}.py` | Checks signals, sizes whole shares, reserves cash, requires a later eligible trade for a fill and manages exits after a symbol drops off the shortlist |
| Audit | `research/`, `reporting/`, `application/replay_progress.py` | Trade journals, manifests, scorecards, trial accounting and optional console progress |

Scanner priority is cumulative volume versus the same elapsed time on the two preceding comparable sessions, then gain versus the prior close, then ticker. Required inputs include a price at most 90 seconds old and at least $1 million of estimated prior-session dollar volume. A stock can rank highly while falling. Rank gates proposals; a pending accepted order can subsequently fill after reranking.

Each strategy starts separately with $1,000. Whole shares and available cash limit the purchase. Planned risk is 3% of equity per trade, with a 5% daily-loss halt and a 20% account drawdown halt on new entries. The simulator keeps managing exits. Settings include a 250 ms modeled feed delay, zero extra decision delay, a 0.05% adverse adjustment on buys and sells, zero explicit fees, a one-hour holding limit, and an exit request five minutes before the regular close. A protective stop can fill at a worse price. The standard target is twice the distance from the actual fill to the stop.

## Strategies and completed experiments

Annual development study: January 6 through December 30, 2016, 250 sessions, AMD/AMZN/NFLX, top two eligible for new proposals. Each result is a separate simulated account.

| Strategy | Signal in plain English | Completed trades | Net USD |
|---|---|---:|---:|
| Opening breakout, 15 minutes | Cross above the first 15 minutes’ high plus one cent | 324 | −81.15 |
| Opening breakout, 5 minutes | Same rule using the first five minutes | 382 | +129.26 |
| VWAP recovery | After 20 warmup bars, touch and hold a rising volume-weighted average, then clear that average and the prior minute's high with the buffer | 222 | −196.36 |
| Rolling high | Cross above the previous five completed minutes’ highest price plus one cent | 82 | −174.01 |
| Rising average | Cross above the rising five-minute average closing price plus one cent | 291 | −178.30 |
| One-bar bull flag | Two rising minutes gain at least 2%, one quieter pullback gives back at most half, then price breaks its high plus one cent | 0 | 0.00 |

The five-minute breakout earned about $0.34 per completed trade and won 45.5%. This was development data. The January 6 pilot is already included in the annual result. On that single day the rising average gained $20.13, the five-minute breakout gained $9.33 and the 15-minute breakout gained $7.08. VWAP and rolling high each lost about $1.64. Bull flag had no fills. In a separate September 12, 2024 pilot on AAPL/AMD/AMZN, VWAP gained $11.33 on two trades and the baseline lost $0.14 on three. All three comparisons were unscored for promotion. Zero fills alone does not distinguish no proposals, rejected orders or unfilled orders.

**Limits.** Replayed trades are reconstructed from final historical records. Real arrival times, later corrections as heard live, bid/ask spreads, queue position, partial fills and available liquidity remain uncertain. Signals can trigger on the still-open minute. Tests change future trades and confirm earlier decisions stay fixed. These results support signal research; broker paper trading is a separate workflow. See [replay rules](docs/INTRABAR_TRADE_REPLAY.md), [strategy details](docs/strategies/2016-study.md), and the [research decision register](docs/decisions.md).

## Running the tools

To work in a fresh checkout without changing the running study, clone separately:

```powershell
git clone --branch docs/2016-research-handoff https://github.com/igbodani/intraday-rsys.git intraday-rsys-handoff
Set-Location .\intraday-rsys-handoff
$env:UV_LINK_MODE = 'copy'
uv sync --frozen
uv run pytest tests/test_intrabar_tape.py tests/test_bull_flag.py -q
uv run ruff check .
```

For the owner's existing setup, keep the companions in their original locations or extract the private companion ZIP to Downloads. The following assumes its contents are under `Downloads\rsys-handoff-companion`. Run replay commands from a study checkout containing `configs\momentum-2016`. Native PowerShell writes both streams through `Tee-Object`.

```powershell
$archive = Join-Path $env:USERPROFILE 'Documents'
$kit = Join-Path $env:USERPROFILE 'Downloads\rsys-handoff-companion'
$exporter = Join-Path $kit 'tools\archive_sip_years.py'
$env:PYTHONPATH = (Resolve-Path .\src).Path
# Existing setup uses the sibling project's interpreter. A fresh synced clone can use .\.venv\Scripts\python.exe.
$py = (Resolve-Path '..\intraday-rsys\.venv\Scripts\python.exe').Path

# Read the wide-run coverage and prepare settings only. No strategy trial is started.
& $py -u "$kit\tools\run_archive_top20.py" --root "$archive" --archive-script "$exporter" --prepare-only

# Reference commands for an authorized experiment with trial budget remaining.
# Run only the intended study, not every example in this block.
# & $py -u .\scripts\backtest_2016.py pilot --root "$archive" --archive-script "$exporter"
# & $py -u .\scripts\backtest_2016.py year --root "$archive" --archive-script "$exporter"
# & $py -u "$kit\tools\run_archive_top20.py" --root "$archive" --archive-script "$exporter" 2>&1 |
#     Tee-Object -FilePath "$archive\top20-2016-01-06.log" -Append
```

To continue **2017 acquisition**, use the original project directory containing the original `scripts/tickers.json` and private `.env`. Only start this if its downloader has stopped. It skips completed packets and verifies the year. The `verify` command can be run once the year is complete.

```powershell
Set-Location "$env:USERPROFILE\OneDrive\Desktop\Projects\intraday-rsys"
$env:PYTHONPATH = (Resolve-Path .\src).Path
$archive = Join-Path $env:USERPROFILE 'Documents'
uv run --env-file .env python -u .\scripts\archive_sip_years.py download --root "$archive" --start-year 2017 --end-year 2017 2>&1 |
    Tee-Object -FilePath "$archive\archive-download-2017.log" -Append
# uv run python -u .\scripts\archive_sip_years.py verify --root "$archive" --start-year 2017 --end-year 2017
```

## What the next engineer should do

1. **Resolve the wide run.** Collect the current process check, final or partial experiment file, manifest, last log lines and available child journals. Preserve all six trial states and any failure. Report the last confirmed stage.
2. **Measure full-universe cost.** Use the logging-enabled version for the next declared run. Measure history loading, session loading, replay speed, memory and simulated time on a bounded sample before estimating runtime. The scanner examines the universe at every distinct trade timestamp. If optimized, require equivalent rankings, proposals, fills and exits with tied timestamps, expiring prices and off-list positions.
3. **Explain results before tuning.** Break down the five-minute breakout by symbol, month and cost sensitivity. Trace the bull flag from setups to proposals, acceptance and fills. Use the real journals for attribution.
4. **Prepare the next independent test.** Freeze scanner, entry, exits and costs before viewing new outcomes. Verify 2017 and review corporate actions across all required dates, including lookback. Extend the wide launcher beyond its January window only after date coverage, resource requirements and account continuity are verified. Reserve unseen dates for final evaluation.
5. **Copilot workflow.** Architect defines scope and acceptance cases; Python engineer implements; quant researcher checks assumptions and leakage; adversarial reviewer checks reproducible failures and negative controls. Start with [agent instructions](AGENTS.md), [Copilot workflow](docs/COPILOT_WORKFLOW.md) and the [readiness tickets](docs/agent-workflow/backtest-readiness-tickets.md).

Historical verification on the logging change: 1,377 tests passed, one opt-in Alpaca integration test was deselected, and Ruff was clean. A synthetic top-20 experiment completed all six strategies. Regression checks compared trading evidence with logging enabled and disabled. For a new code change, record the actual commit and rerun `uv run pytest tests/ -q` and `uv run ruff check .`.

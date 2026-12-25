# intraday-rsys

Offline, synthetic-first implementation of the intraday research system governed by `AGENTS.md` and `docs/`. Alpaca historical bars and individual trades can be cached and replayed offline. No broker orders or live trading are implemented. Credential-backed provider verification remains outstanding.

Start with [the package and model map](docs/ARCHITECTURE.md) and [the documentation index](docs/README.md). Each functional package owns a `models.py`; runtime services live beside it.

For Windows cache-path and recovery fixes, test commands and platform-specific
test limits, see [Windows portability verification](docs/WINDOWS_PORTABILITY_REPAIR.md).

For agent-assisted development, use [the Copilot workflow](docs/COPILOT_WORKFLOW.md): four specialist agents, project/path instructions, reusable skills, task prompts and automated configuration/test checks.

The next agent work order is [the backtest-readiness plan](docs/agent-workflow/backtest-readiness-plan.md), with ordered [development tickets](docs/agent-workflow/backtest-readiness-tickets.md) and a [testing plan](docs/agent-workflow/backtest-readiness-tests.md). BR-01–BR-06 provide streaming evidence, progress, status/recovery, [local-data preflight](docs/DATA_PREFLIGHT.md), [compact history evidence](docs/HISTORY_EVIDENCE.md) and [explicitly enabled Alpaca validation](docs/ALPACA_PROVIDER_VALIDATION.md). The [experiment runner](docs/EXPERIMENT_RUNNER.md) now executes finite plans on pinned local data and retains every attempt. Real-provider validation remains unrun; the next step is the explicitly enabled bounded sample and BR-07 manual reconciliation.

The next independent engineering task is [compact run evidence](docs/agent-workflow/compact-run-evidence-plan.md): reduce duplicated decision records in manifests, session summaries and HTML while preserving trades, integrity checks and legacy readers. The document is an implementation and test plan; the storage change is not implemented yet.

For a fixed stock list, a multi-year date range, selectable regular or extended hours, and ORB versus VWAP experiments on individual trades, follow [the trade replay walkthrough](docs/INTRABAR_TRADE_REPLAY.md).

To compare four momentum strategies on the same historical trades, see the [research notes and PowerShell walkthrough](docs/strategies/momentum-experiments.md).

## Current behavior

- Configuration: isolated fixture, research and replay profiles; unresolved research decisions remain named blockers.
- Run evidence: transactional SQLite attempts, immutable resolved inputs, provenance hashes, failure retention, crash recovery and credential redaction.
- Data: typed nanosecond events, quality checks, coverage manifests, and a declared 2024 NYSE calendar with DST and early closes.
- Replay: availability-ordered events, internally scheduled minute closures, immutable historical contexts, trade-built forming/closed/revised bars, optional quote state and an offline parity comparator.
- Observations: completed-bar callbacks on new completed publications; separately opted-in intrabar callbacks after each availability batch. Two named synthetic observers can run through the CLI and record the versions they read, including evaluations that produce no decision.

- Synthetic account sessions: scanner ranking, ORB/VWAP, owned cash reservations, fill-time sizing, entry-interval protection, independent timers, net metrics, guarded comparison and portable reports. The bar session runner now uses ReplayRunner-backed source views and the shared phase clock.
- Public account execution: version-2 `rsys run` configuration runs several bar-input or trade-input sessions with fresh daily strategies, persistent equity and risk state, complete retained inputs/fills, partial failure evidence, metrics and reports. Trade decisions run at phase 40, exits at 60 and rank-ordered entries at 70.
- Explicit policies: current-equity sizing, daily-loss and account-drawdown entry halts, adverse execution costs, fixed fees, feed delay and decision latency. Halts release pending reservations while protective exits continue. Dated/as-of synthetic scanner history now runs through the public CLI in both input modes, with explicit freshness limits and retained ranking/revision evidence. See [the history-scanner guide](docs/HISTORY_SCANNER_INTEGRATION.md).

Read [PUBLIC_SESSION_RUNS.md](docs/PUBLIC_SESSION_RUNS.md) for the new interface, policy semantics and retained evidence, and [CURRENT_SYSTEM_AND_NEXT_STEPS.md](docs/CURRENT_SYSTEM_AND_NEXT_STEPS.md) for the module/test inventory and Copilot work order. [DEVELOP_REPAIR_RESULTS.md](docs/DEVELOP_REPAIR_RESULTS.md), [M2_REPAIR_RESULTS.md](docs/M2_REPAIR_RESULTS.md) and [R3_REPAIR_RESULTS.md](docs/R3_REPAIR_RESULTS.md) retain the repair history.

See [ALPACA_LOCAL_BACKTEST.md](docs/ALPACA_LOCAL_BACKTEST.md) for download/cache/backtest commands, deliberately blocked configuration templates, data-quality checks and remaining provider verification.

For a completed regular-hours SIP archive, follow the [2016 momentum study](docs/strategies/2016-study.md) to run a one-day pilot and a six-strategy annual comparison.

## Run locally

Python 3.12 or newer and `uv` are required. Recreate your environment locally; do not reuse a virtual environment copied from another operating system.

```bash
uv sync --frozen --group dev
uv run rsys validate --config configs/fixture.yaml
uv run rsys validate --config configs/baseline_pending.yaml  # expected exit 2: unresolved research decisions
uv run rsys replay --config configs/replay_bar_fixture.yaml --out auto
uv run rsys replay --config configs/replay_trade_fixture.yaml --out auto
uv run rsys replay --config configs/replay_intrabar_observer_fixture.yaml --out auto
uv run rsys replay --config configs/replay_closed_observer_fixture.yaml --out auto
uv run rsys fixture --case all --out runs/fixture
uv run rsys run --config fixtures/standalone_run_fixture.json --out runs/orb --report
uv run rsys run --config fixtures/standalone_vwap_fixture.json --out runs/vwap --report
uv run rsys run --config fixtures/sessions_bar_fixture.json --out runs/sessions-bar --report
uv run rsys run --config fixtures/sessions_trade_fixture.json --out runs/sessions-trade --report
uv run pytest tests/ -q
uv run ruff check .
```

The pre-data repair suite contains **937 passing tests**, including 36 Alpaca pipeline cases, 25 historical-comparison cases and 25 trade-condition cases. See [PRE_DATA_VALIDATION.md](docs/PRE_DATA_VALIDATION.md) for the defects, regression controls and remaining provider checks. Replay input paths resolve relative to the config file. `--out auto` uses `<config parent>/../runs/replay/<config stem>`; each invocation creates a fresh attempt under `attempts/<run_id>/`, with its own trace and manifest. An explicit output root may be reused to accumulate attempts without overwriting them. Repeated identical inputs have distinct run IDs and identical semantic trace hashes.

## Replay limits and configuration migration

The `rsys replay` CLI supports one declared regular session in the 2024 calendar, one-minute intervals, raw units and synthetic aggregation/quote policies. Unknown rules, unsupported intervals/unit policies, incompatible profiles and invalid coverage dates fail validation. `recorded_receipt` requires receipt timestamps; `modeled_availability` requires an explicit nonnegative `modeled_delay_ms`. Receipt timestamps in the supplied fixtures are synthetic examples, not captured market traffic.

Coverage now declares `window_start_at`, `required_boundary_at`, `available_through_at`, provider, feed, instruments and calendar version. Input JSON separately declares the expected event inventory and observed/no-trade/missing-delivery state for each requested minute. A timer alone never establishes completeness. A verified quiet minute does not create a fabricated flat bar. See the supplied configs and [contracts](docs/contracts.md) for the schema.

Late trades, corrections and actions may change later observations. They cannot change a previously saved context or publish a new version into the past. Unsupported split-straddled bars are invalidated and the run is retained as non-success. This is a conservative rejection, not a complete cross-split feature/position conversion implementation.

Quote freshness is measured from availability at the decision clock under the declared synthetic policy. Stale, invalid, crossed, locked or one-sided quotes are unavailable through `latest_quote()`; diagnostic state remains accessible. Quotes never contribute trade volume or create trade bars. No real feed policy or entitlement has been verified.

## Current limits and next ticket

The account/session layer is a tested synthetic subset of M2. Public trade/multi-session execution and explicit research risk/cost policies now exist. The initial Alpaca raw-bar download/cache path and date guards now exist. Next, verify credentials/feed coverage and a small real-data sample, resolve research settings and expand the bounded data/action/calendar support. The public history scanner derives scores from declared minute observations at each bounded replay decision; audited provider history is still missing. The detailed gates are in [CURRENT_SYSTEM_AND_NEXT_STEPS.md](docs/CURRENT_SYSTEM_AND_NEXT_STEPS.md).

`fixture`, `run` and `compare` execute real software paths. `final-evaluate` is deliberately blocked with exit 5. `rsys replay` remains data-only; `rsys run` accepts legacy synthetic bars or the new explicit bar/trade session schema. Version-2 composition requires flat intermediate sessions; a final open snapshot must be explicitly allowed and remains diagnostic. No real data acquisition, broker account, historical-performance evidence, optimizer, paper/live trading or final evaluation is implemented. D09/D12/D22 remain Open; D13/D16/D17 are Proposed. D10/D11 are enforced when explicitly configured through the version-2 synthetic interface; the pending research YAML and historical experiment protocol remain blocked.

Missing IEX candles? See [sparse market data](docs/SPARSE_MARKET_DATA.md) for
cache enrichment, continued replay, and clearly labeled IEX-based estimates.

### Watch an intrabar replay

Append these options to a pinned `trade-backtest` or trade-tape `experiment` command.
Omit them to disable the extra diagnostics. Each arm writes to its own attempt.
No option changes the scanner frequency, trading rules, account or evidence settings.

| Options | What appears on stderr |
| --- | --- |
| `--flow normal` | Shortlist changes, proposals, risk checks, reservations, rejections, attempts, cancellations, fills and minute account snapshots |
| `--flow detailed` | Also shows skipped previews, individual conditions, failed checks, order waits and exit checks |
| `--flow trace` | Adds complete scanner rankings and exclusions on each scan. Use for short sessions because output can grow quickly |
| `--dashboard --dashboard-refresh 2` | Refresh the dashboard at replay checkpoints every two wall-clock seconds. The default is one second. Start and finish always render |
| `--flow detailed --log-symbol AAA --log-event evaluation` | Show only AAA strategy checks |
| `--log-strategy baseline --log-event filled` | Show confirmed buys for one experiment arm |

`--flow dashboard` also selects the dashboard. Interactive terminals redraw in
place. Redirected stderr receives successive snapshots. The optional filters
affect the console only. Use a strategy ID or arm name. On the dashboard the
event filter applies to recent activity. Account totals still cover the whole
strategy. The separate raw `--watch` stream goes to stdout. Use `--progress`
to see loading progress during large sessions.

Strategies run sequentially. The comparison shows the latest session for each
arm seen so far. Counts and realized P&L reset each day. Equity follows the
simulated account across days. Open P&L uses marked value less purchase basis,
before prospective exit costs. Scanner gain is a fractional return.
The ETA is for the current session, from simulated time divided by elapsed
replay time after loading. CPU measures process time as a percentage of one
core since replay began. Resident process memory is read on Linux and Windows
when available. The slowest measured stage compares cumulative timings for
loading, ranking, strategy previews, entry execution and logging. These are
diagnostic samples, not an exhaustive profiler. Entry timing can include logging.

#### Follow one proposal

Use the attempt, session and proposal_id in `flow.jsonl`. Order and position
IDs appear as they become available. An adapter result is provisional until
the execution risk check completes. Only FILLED and EXIT confirm transactions.
The risk breakdown checks affordability and risk at the minimum share increment.
The pending row records the actual accepted quantity and reservation. The
strategy explanation is a read-only calculation against the state just before
preview. The signal and final decision come from the simulator.

| File under logs/ | Contents |
| --- | --- |
| application.log | Session boundaries, transactions and important outcomes |
| scanner.jsonl.gz | Rankings and shortlist changes |
| evaluations.jsonl.gz | Condition results in detailed and trace modes |
| proposals.jsonl.gz | Proposals, risk assessments and rejections |
| orders.jsonl.gz | Pending orders, attempts, waiting, cancellations and fills |
| positions.jsonl.gz | Purchases, sales and minute snapshots with tracking IDs |
| performance.jsonl | Speed, session ETA, CPU, memory and stage timings |
| errors.log | Exception type, failing function and line, run and UTC time. Raw exception text is omitted to avoid disclosing credentials |

All journals use JSON lines. Compressed files close at attempt completion.
Market timestamps are Eastern session milliseconds from midnight.
Keep the research journal `events.jsonl.gz` for reproducibility.
Run `pytest tests/test_flow.py tests/test_intrabar_tape.py` for offline checks.
The fixtures are synthetic and do not establish market-scale performance.

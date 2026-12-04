# Run the 2016 momentum study from the SIP archive

Use a second PowerShell window in your original project folder. The first window can keep downloading 2017. Set up the research checkout once. The archive script is the local copy used to download 2016.

```powershell
git fetch origin
git worktree add --detach ..\rsys-study-2016 origin/feat/2016-momentum-study
Set-Location ..\rsys-study-2016
uv run python -u scripts/backtest_2016.py pilot --root 'C:\Users\danig\Documents' --archive-script '..\intraday-rsys\scripts\archive_sip_years.py'
```

If the checkout already exists, enter it and use the last command. Once the pilot succeeds, stay in that folder and run the annual study.

```powershell
uv run python -u scripts/backtest_2016.py year --root 'C:\Users\danig\Documents' --archive-script '..\intraday-rsys\scripts\archive_sip_years.py'
```

### Resume after an export stopped on a repeated SIP trade number

From the existing study folder, update the checkout and run the pilot against the same archive. These commands work with the original project's Python environment and load the strategy code from the study folder.

```powershell
git fetch origin
git switch --detach origin/feat/2016-momentum-study
$env:PYTHONPATH = (Resolve-Path .\src).Path
& '..\intraday-rsys\.venv\Scripts\python.exe' -u .\scripts\backtest_2016.py pilot --root 'C:\Users\danig\Documents' --archive-script '..\intraday-rsys\scripts\archive_sip_years.py'
```

The exporter checks the selected packets again. It reuses your saved market data and starts allocating strategy trials only after export succeeds.

The pilot replays January 6. The year replays 250 sessions from January 6 to December 30. January 4 and 5 supply scanner history. The annual results include the pilot date once. Each account starts at $1,000 and carries its balance and risk state across the annual run. All dates are development data. The command shows local export progress, the current strategy and the current session. It ends with the path to the report and manifest. The experiment records one trial per arm, including failures. Running the same completed study again consumes its existing trial budget. Keep the original results and record any subsequent comparison separately.

The runner looks for the verified 2016 year report, then reads and checks the archived packets selected by the configuration. It exports a separate, uncompressed local replay cache shared by both runs. Each run has its own pins, configuration and results under `<archive>/rsys-research/momentum-2016-v1`. Allow space for this cache in addition to the ongoing downloads. The archive reader opens the shared catalog read-only. Data export and replay work offline.

## What this experiment measures

The fixed basket is AMD, AMZN and NFLX. The Alpaca corporate-actions query over January 1–December 31, 2016 returned zero announcements across these three names. A separate query including AAPL returned four cash dividends, so the 2024 AAPL pilot review cannot be reused for this year. This is a provider-scoped review. It does not establish historic Alpaca tradability. This deliberately small basket tests the pipeline and account results for these names. A wider 2016 test needs an independently chosen basket, adequate corporate-action coverage and a measured run time. Today's stock list can omit companies that later disappeared.

The scanner selects up to two stocks by trading volume relative to the same time on the two preceding comparable days. A price must be recent and the prior session must meet the $1 million dollar-volume rule. A stock can rank highly even when its price is falling. Every strategy receives the same ranks, source trades, $1,000 capital, 3% per-trade risk budget, 5% daily-loss halt, 20% peak drawdown halt, 0.05% adverse fill adjustment, 250 ms data delay and whole-share sizing. All positions have a 60-minute time limit and the account requests exits five minutes before the actual session close, including short days. A signal requires a later eligible print to fill. Trade-only data cannot determine the bid/ask spread, queue or liquidity available to a particular order.

| Strategy | What prompts a proposed purchase |
| --- | --- |
| Opening breakout, 15 minutes (baseline) | Price clears the high of the first 15 minutes plus the buffer. |
| Opening breakout, 5 minutes | Same rule with a five-minute opening window. |
| VWAP recovery | After the warmup, price dips to a rising volume-weighted average and recovers above the prior minute's high and the average. |
| Rolling high | Price crosses the high of the five most recently completed minutes plus the buffer. |
| Rising average | Price crosses back over a rising five-minute average plus the buffer. |
| One-bar bull flag | Two consecutive rising green minutes gain at least 2% from the first open to the second close. One quieter red minute follows and gives back at most half of the advance from the first open to the high. A subsequent trade must cross above the pullback high plus one cent in the next minute. |

For the bull flag, the second minute closes above the first close and reaches at least its high. The pullback stays below or at that peak, closes below the second close, and trades fewer shares than the average of the two rising minutes. The stop is one tick below the pullback low rounded down to a tick. Reaching the stop before the crossing invalidates the setup. Missing minutes clear the pattern. The target is twice the distance from the actual simulated fill to the stop. These numerical cutoffs are declared test choices. They can be reviewed in `configs/momentum-2016/study.json`. The study compares whole strategies, each with its own protective exit.

## Where the ideas come from

- Ross Cameron describes waiting for a quick rise, a pullback and the first candle to make a new high. His published stock selection also uses a news catalyst, unusually high volume, a large price gain and a limited supply of tradable shares. The bull-flag arm isolates the regular-hours price and volume pattern. Testing a premarket-high breakout would require premarket trades. Add dated news and shares-available data before attributing results to his complete method. [Warrior Trading day trading guide](https://media.warriortrading.com/2021/05/05144410/Warrior-Trading-Day-Trading-Guide-v2.pdf) · [Stock selection](https://cdn.warriortrading.com/warriortrading.com/assets/Warrior%20Trading%20-%20Stock%20Selection.pdf)
- Zarattini, Barbon and Aziz studied the five-minute opening breakout in unusually active US stocks over 2016–2023. Our regularly updated shortlist, two-session comparison, account size, long-only entries and exits differ from the paper. Its sample includes 2016. [Authors' paper](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4729284)
- The two rolling rules and their longer-horizon research background are described in the [existing strategy guide](momentum-experiments.md). A reported trader's income and a published historical simulation cannot establish expected returns for this system. [FTC findings on Warrior Trading earnings claims](https://www.ftc.gov/enforcement/refunds/warrior-trading-refunds)

## Reading the report

1. In `experiment.json`, check each arm has a successful state and an available scorecard. Inspect its trade count, net dollars after costs, average result per trade and session-end drawdown (largest peak-to-low fall measured at session closes). Keep zero-trade sessions and failed attempts visible.
2. Inspect the per-session records and a few `events.jsonl.gz` traces. Check ranks, signals, later fills and exits. See whether one month, one symbol or one outsized winner explains the result. Retain the neutral cash outcome of $0 gain as a simple reference.
3. Record the next test before viewing outcomes. Keep the strategy settings fixed for a larger reviewed basket; test increased fill costs separately. Leave later unseen dates sealed until the candidates and decision rules are frozen. As the published opening-range study included 2016–2023, use an untouched later period outside those dates for a stronger independent check. The published rules and your starting basket do not support a market-wide or guaranteed-profit claim.

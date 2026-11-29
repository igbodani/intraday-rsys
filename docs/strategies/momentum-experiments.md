# Testing momentum on the scanner shortlist

This study asks whether a stock that is unusually active offers a useful buy signal when it breaks a recent high or crosses back above a rising average. It runs four separate simulated accounts on the same recorded trades. The first two are the existing opening-range breakout (ORB) and volume-weighted average price (VWAP) strategies.

## What the research supports

- Brock, Lakonishok and LeBaron (1992) tested moving-average and trading-range rules on the Dow Jones index over 1897–1986. Their study motivates two distinct entry ideas. Applying them to individual stocks and one-minute observations is a new hypothesis. [Journal of Finance paper](https://doi.org/10.1111/j.1540-6261.1992.tb04681.x)
- Zarattini, Barbon and Aziz (2024) studied a five-minute opening-range breakout in US stocks and the effect of selecting stocks with unusually high opening volume. They compared the first five minutes against 14 prior sessions and applied additional filters. Our scanner updates throughout the session and the pilot has two history days. Keep the scanner fixed for the entry comparison, then test its contribution separately. [Swiss Finance Institute working paper, sections 3–4](https://alexandria.unisg.ch/server/api/core/bitstreams/3c2989c4-688d-4d78-8a71-f02690990d51/content)
- Heston, Korajczyk and Sadka (2010) documented continuation at the same half-hour on different days and very short-term reversals. Time scale matters. A positive result at one horizon gives no estimate for the returns of our five-minute rules. [Kellogg research summary](https://www.kellogg.northwestern.edu/academics-research/research/detail/2010/intraday-patterns-in-the-cross-section-of-stock-returns/)

## What makes a proposal

| Arm | What must happen while the symbol is on the shortlist | Initial protective exit |
|---|---|---|
| ORB (baseline) | Price crosses strictly above the first 15 minutes’ high plus one cent. | Opening-range low |
| VWAP | After 20 observed minutes, a rising volume-weighted price average, and a completed dip that holds it, price clears the average and the previous minute’s high by more than one cent. | One cent below the lowest price during the dip and recovery |
| Rolling high | Price crosses from at or below to strictly above the highest high of the last five completed minutes plus one cent. The level updates each minute, so an afternoon breakout can qualify. | Lowest low of those five minutes |
| Rising average | The mean of the last five closing prices exceeds the previous five-close mean. Price crosses from at or below to strictly above the new mean plus one cent. | Lowest low of the last five completed minutes |

For the two new rules, the level and protective exit are fixed throughout the open minute. If the recent high was $12.00, a move from $12.01 to $12.02 qualifies for the rolling-high proposal. Merely joining the shortlist while already above the level does not qualify. Rising average needs six completed minutes for its first slope comparison. An empty minute clears the rolling history. Both rules start fresh each session, allow a new crossing after a rejected or expired proposal, and finish for that symbol after one filled position closes.

The runner first applies all trades with the same timestamp across symbols. New proposals are limited to the current top group. Cash, risk limits, eligible trade prices and delay determine subsequent fills. A held stock still receives exit checks if it leaves the shortlist. The target is twice the distance from the simulated purchase price to the protective exit. The account also enforces the holding timer and end-of-session exit.

## Settings and scanner checks

The example explicitly sets `lookback_bars: 5`, `buffer_ticks: 1`, `tick: "0.01"` and `target_r: "2"` for both new arms. Five completed minutes and one cent are proposed comparison settings. They have no measured optimum. Strategy settings belong in each arm's `strategy_config`. The scanner, account and trading dates come from the base config.

For the three-symbol pilot, the scanner divides shares traded so far by the mean shares traded by the same instant on the two history days. It excludes missing inputs, zero comparison volume, stale prices over 90 seconds, and stocks below the $1 million prior-session dollar-volume requirement. It sorts by relative volume, then gain from the prior regular close, then ticker, and takes up to two names. A top-ranked stock can still be down for the day. Requiring positive gain or a minimum relative volume would be a separate scanner experiment.

## Run the development pilot in PowerShell

From the project root, reuse the exact pilot config and tape list from the previous ORB/VWAP comparison. This example creates a separate local plan and output folder. In the same folder, relative tape and base-config paths continue to resolve correctly.

```powershell
$prior = Get-Content .\configs\pilot-plan.local.json -Raw | ConvertFrom-Json
$plan = Get-Content .\configs\experiment.momentum.example.json -Raw | ConvertFrom-Json
$plan.base_config = $prior.base_config
$plan.trade_pins = $prior.trade_pins
$path = Join-Path $PWD 'configs\momentum.local.json'
[IO.File]::WriteAllText($path, ($plan | ConvertTo-Json -Depth 20))
uv run pytest tests/test_momentum_entries.py tests/test_scanner.py tests/test_intrabar_tape.py -v
uv run rsys experiment --plan $path --out runs/momentum-pilot
```

The experiment command prints the final manifest and HTML report. To see progress while it runs, open a second PowerShell window in the project directory after the experiment starts and run:

```powershell
$run = Get-ChildItem .\runs\momentum-pilot\experiments -Directory |
    Sort-Object Name -Descending | Select-Object -First 1
do {
    $result = Get-Content (Join-Path $run.FullName 'experiment.json') -Raw | ConvertFrom-Json
    $result.arms | Select-Object name, state | Format-Table -AutoSize
    if (Test-Path (Join-Path $run.FullName 'manifest.json')) { break }
    Start-Sleep -Seconds 5
} while ($true)
```

## Interpreting the results

1. Use the pilot to inspect the time, rank, signal price, stop, later buy and exit in each arm's trace. A scanner selection alone can produce zero proposals. A proposal can also be rejected or expire without a purchase.
2. Before looking at further outcomes, record the universe, planned development dates, settings, comparisons, costs and trial budget. Keep earlier experiments in the research record. Each execution of an arm consumes a trial. Retain failures and zero-trade sessions.
3. Compare net dollars, completed trades, average dollars per trade, time invested and session-end drawdown, including results by year. Session-end drawdown can miss a larger loss earlier that day. ORB and VWAP have different protective exits, so the four-way result measures the complete strategy. To isolate a setting, hold all others fixed.
4. To test whether ranking adds value, run a separate scanner study on identical tapes with the same entry, exit and risk rules. Compare the pilot's `top_n: 2` with all three eligible names. This changes competition for limited cash. Separate results by date and reserve unseen dates for validation and the protected final evaluation.
5. The frozen list describes today's selected symbols. Scale up by measuring time and peak memory on a representative session first. The intrabar scanner evaluates the universe at each distinct trade timestamp. A full-universe ranking check alone cannot establish that a decade of ticks fits the available computer.

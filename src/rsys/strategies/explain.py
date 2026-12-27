"""Read-only diagnostics for the forming-bar rules."""

from copy import copy

from rsys.account.money import floor_step
from rsys.strategies.models import OrbState, VwapState
from rsys.strategies.momentum import BullFlagStrategy, LevelCrossStrategy, MomentumEntry
from rsys.strategies.orb import OrbStrategy


def explain(st, b, previous, point):
    c = st.config
    checks = {}
    values = {
        "price": b.close,
        "previous": previous,
        "state": str(getattr(st, "state", "")),
    }
    if isinstance(st, LevelCrossStrategy):
        trigger = st.trigger
        checks.update(active=not st.done, no_existing_stop=st.stop is None)
        h = getattr(st, "history", ())
        if isinstance(st, BullFlagStrategy):
            checks["three_bars"] = len(h) == 3
            if len(h) == 3:
                a, z, d = h
                checks.update(
                    first_green=a.close > a.open,
                    second_green=z.close > z.open,
                    higher_close=z.close > a.close,
                    higher_high=z.high >= a.high,
                    minimum_rise=z.close >= a.open * (1 + c.min_rise_fraction),
                    red_pullback=d.close < d.open,
                    lower_close=d.close < z.close,
                    lower_high=d.high <= z.high,
                    giveback=d.low
                    >= z.high - (z.high - a.open) * c.max_giveback_fraction,
                    lower_volume=0 < d.volume < (a.volume + z.volume) / 2,
                )
            if st.window_low is not None:
                checks["support_held"] = b.low > st.window_low
        elif hasattr(st, "entry"):
            checks["lookback"] = len(h) >= c.lookback_bars
            if st.entry != MomentumEntry.RANGE and checks["lookback"]:
                checks["rising_average"] = trigger is not None
        checks["trigger_ready"] = trigger is not None
        if trigger is not None and st.window_low is not None:
            checks["valid_stop"] = 0 < floor_step(st.window_low, c.tick) < b.close
    else:
        checks["before_deadline"] = (
            c.entry_deadline_ms is None or point < c.entry_deadline_ms
        )
        if isinstance(st, OrbStrategy):
            checks.update(
                eligible_state=st.state in (OrbState.ARMED, OrbState.COLLECT_RANGE),
                range_ended=b.bar_start_ms >= st._range_end_ms,
                complete_range=st._range_starts
                == set(
                    range(
                        st.session_open_ms,
                        st._range_end_ms,
                        c.base_interval_minutes * 60000,
                    )
                ),
                positive_range=st.range_high is not None
                and st.range_low is not None
                and st.range_high > st.range_low,
            )
            trigger = (
                None
                if st.range_high is None
                else st.range_high + c.breakout_buffer_ticks * c.tick
            )
            if previous is None:
                previous = st.previous_close
        else:
            checks.update(
                pullback=st.state == VwapState.PULLBACK,
                continuous=st._last_start is None
                or b.bar_start_ms == st._last_start + c.base_interval_minutes * 60000,
            )
            trial = copy(st)
            trial._vwap_history = st._vwap_history[-c.slope_lookback_bars :]
            v = trial._update_vwap(b)
            buf = c.confirmation_buffer_ticks * c.tick
            values.update(vwap=v, previous_high=st._previous_high, age=st.age + 1)
            checks.update(
                vwap_available=v is not None,
                rising=trial._slope_rising(),
                confirmation_window=2 <= st.age + 1 <= c.pullback_max_bars,
                above_vwap=v is not None and b.close > v + buf,
                above_previous_high=st._previous_high is not None
                and b.close > st._previous_high + buf,
            )
            return checks, values
    values["trigger"] = trigger
    if trigger is not None:
        checks.update(
            previous_at_or_below=previous is not None and previous <= trigger,
            breakout=b.close > trigger,
        )
    return checks, values

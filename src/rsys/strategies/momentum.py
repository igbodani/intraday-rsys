"""Long-only crossings of levels frozen at the last completed minute."""

from collections import deque
from decimal import Decimal

from rsys.account.models import Proposal
from rsys.account.money import ceil_step, floor_step
from rsys.strategies.models import (
    BullFlagConfig,
    CompletedBar,
    MomentumConfig,
    MomentumEntry,
)


class LevelCrossStrategy:
    """Share proposal, fill and exit behavior across intrabar level crossings."""

    def __init__(self, symbol, strategy_id, config):
        self.symbol, self.strategy_id, self.config = symbol, strategy_id, config
        self.trigger: Decimal | None = None
        self.window_low: Decimal | None = None
        self.stop: Decimal | None = None
        self.done = False

    def preview(self, bar, previous_price, available_at_ns):
        if (
            self.done
            or self.stop is not None
            or self.trigger is None
            or previous_price is None
            or not previous_price <= self.trigger < bar.close
        ):
            return None
        stop = floor_step(self.window_low, self.config.tick)
        if not 0 < stop < bar.close:
            return None
        self.stop = stop
        # Same pending-entry lifetime as the existing one-minute ORB/VWAP rules.
        expiry = (bar.available_at_ms // 60_000 + 2) * 60_000 - bar.available_at_ms
        return Proposal(
            symbol=self.symbol,
            quantity=Decimal(0),
            signal_price=bar.close,
            stop=stop,
            target=None,
            decision_time_ms=bar.available_at_ms,
            strategy_id=self.strategy_id,
            proposal_id=f"{self.strategy_id}:{available_at_ns}:{self.symbol}",
            expiry_ms=expiry,
        )

    def on_rejected_or_expired(self):
        self.stop = None

    def on_filled(self, entry_fill):
        risk = entry_fill - self.stop
        return ceil_step(entry_fill + self.config.target_r * risk, self.config.tick)

    def on_position_closed(self):
        self.done = True


class RollingMomentumStrategy(LevelCrossStrategy):
    def __init__(self, symbol: str, entry: MomentumEntry, config: MomentumConfig):
        super().__init__(symbol, entry.value, config)
        self.entry = entry
        self.history: deque[CompletedBar] = deque(maxlen=config.lookback_bars)
        self.mean: Decimal | None = None

    def on_missing_minute(self, start_ms, *, known):
        # Both rules need consecutive observed minutes, including the slope comparison.
        self.history.clear()
        self.mean = self.trigger = self.window_low = None

    def on_completed_bar(self, bar: CompletedBar, *, is_candidate: bool):
        if self.done:
            return
        if self.history and bar.bar_start_ms != self.history[-1].bar_start_ms + 60_000:
            self.on_missing_minute(bar.bar_start_ms, known=False)
        self.history.append(bar)
        if len(self.history) < self.config.lookback_bars:
            return
        self.window_low = min(b.low for b in self.history)
        buffer = self.config.buffer_ticks * self.config.tick
        if self.entry == MomentumEntry.RANGE:
            self.trigger = max(b.high for b in self.history) + buffer
        else:
            previous_mean = self.mean
            self.mean = sum(b.close for b in self.history) / len(self.history)
            self.trigger = (
                self.mean + buffer
                if previous_mean is not None and self.mean > previous_mean
                else None
            )


class BullFlagStrategy(LevelCrossStrategy):
    """A two-minute advance, a single quieter pullback, and a later recovery."""

    ID = "bull_flag_one_bar_v1"

    def __init__(self, symbol: str, config: BullFlagConfig):
        super().__init__(symbol, self.ID, config)
        self.history: deque[CompletedBar] = deque(maxlen=3)

    def on_missing_minute(self, start_ms, *, known):
        self.history.clear()
        self.trigger = self.window_low = None

    def on_completed_bar(self, bar: CompletedBar, *, is_candidate: bool):
        if self.done:
            return
        if self.history and bar.bar_start_ms != self.history[-1].bar_start_ms + 60_000:
            self.on_missing_minute(bar.bar_start_ms, known=False)
        self.history.append(bar)
        self.trigger = self.window_low = None
        if len(self.history) < 3:
            return
        first, second, dip = self.history
        if not (
            first.close > first.open
            and second.close > second.open
            and second.close > first.close
            and second.high >= first.high
            and second.close >= first.open * (1 + self.config.min_rise_fraction)
        ):
            return
        giveback = (second.high - first.open) * self.config.max_giveback_fraction
        if not (
            dip.close < dip.open
            and dip.close < second.close
            and dip.high <= second.high
            and dip.low >= second.high - giveback
            and 0 < dip.volume < (first.volume + second.volume) / 2
        ):
            return
        self.trigger = dip.high + self.config.buffer_ticks * self.config.tick
        self.window_low = floor_step(dip.low, self.config.tick) - self.config.tick

    def preview(self, bar, previous_price, available_at_ns):
        # The forming low includes earlier prints even if this stock was off-list.
        if self.window_low is not None and bar.low <= self.window_low:
            self.trigger = None
        return super().preview(bar, previous_price, available_at_ns)

"""Long-only crossings of levels frozen at the last completed minute."""

from collections import deque
from decimal import Decimal

from rsys.account.models import Proposal
from rsys.account.money import ceil_step, floor_step
from rsys.strategies.models import CompletedBar, MomentumConfig, MomentumEntry


class RollingMomentumStrategy:
    def __init__(self, symbol: str, entry: MomentumEntry, config: MomentumConfig):
        self.symbol, self.entry, self.config = symbol, entry, config
        self.history: deque[CompletedBar] = deque(maxlen=config.lookback_bars)
        self.mean: Decimal | None = None
        self.trigger: Decimal | None = None
        self.window_low: Decimal | None = None
        self.stop: Decimal | None = None
        self.done = False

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
            strategy_id=self.entry.value,
            proposal_id=f"{self.entry.value}:{available_at_ns}:{self.symbol}",
            expiry_ms=expiry,
        )

    def on_rejected_or_expired(self):
        self.stop = None

    def on_filled(self, entry_fill):
        risk = entry_fill - self.stop
        return ceil_step(entry_fill + self.config.target_r * risk, self.config.tick)

    def on_position_closed(self):
        self.done = True

"""Wall-clock progress for historical trade replays, independent of retained evidence."""

from threading import Event, Lock, Thread
from time import monotonic


class ReplayProgress:
    def __init__(self, emit, *, interval=10):
        self.emit = emit
        self.interval = interval
        self.stop = Event()
        self.lock = Lock()
        self.stage = None
        self.thread = Thread(
            target=self._heartbeat, name="replay-progress", daemon=True
        )

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.stop.set()
        self.thread.join()
        if exc_type and self.stage:
            with self.lock:
                self._show(f"stopped ({exc_type.__name__})")

    def _heartbeat(self):
        while not self.stop.wait(self.interval):
            with self.lock:
                if self.stage:
                    self._show("progress")

    def _begin(self, stage, total, units):
        with self.lock:
            self.stage, self.total, self.units = stage, total, units
            self.done = self.proposals = self.buys = self.sells = 0
            self.symbol = self.market_ms = None
            self.started = monotonic()
            self._show("starting")

    def _show(self, status):
        details = f" | symbol={self.symbol}" if self.symbol else ""
        if self.units == "trades":
            if self.market_ms is not None:
                second = self.market_ms // 1000
                details += f" | market {second // 3600:02}:{second // 60 % 60:02}:{second % 60:02} ET"
            details += f" | proposals={self.proposals:,} buys={self.buys:,} sells={self.sells:,}"
        self.emit(
            f"  {self.stage} | {status} | {self.done:,}/{self.total:,} {self.units}"
            f"{details} | elapsed {monotonic() - self.started:.0f}s"
        )

    def loading(self, stage, symbols):
        self._begin(stage, len(symbols), "symbols")
        for symbol in symbols:
            with self.lock:
                self.symbol = symbol
            yield symbol
            with self.lock:
                self.done += 1
        self.finish()

    def start_market(self, total):
        self._begin("Replaying trades", total, "trades")

    def advance(self, market_ms, trades):
        with self.lock:
            self.market_ms = market_ms
            self.done += trades

    def observe(self, event):
        if event["kind"] == "fill":
            with self.lock:
                self.buys += event["status"] == "FILLED"
                self.sells += event["status"] == "EXIT"
        elif event.get("signals"):
            with self.lock:
                self.proposals += len(event["signals"])

    def finish(self):
        with self.lock:
            self._show("complete")
            self.stage = None

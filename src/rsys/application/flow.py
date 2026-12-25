"""Optional replay diagnostics, independent of the research journal."""

import json
import sys
from collections import Counter
from time import perf_counter


class ReplayFlow:
    def __init__(self, stream, mode, strategy, day):
        self.day = day
        self.stream = stream
        self.mode = mode
        self.strategy = strategy
        self.last_point = 0
        self.start = perf_counter()
        self.counts = Counter()
        self.top = None
        self.ids = {}
        self.console = True

    def emit(self, point, event, symbol=None, **fields):
        self.last_point = point
        self.counts[event] += 1
        if event == "proposal":
            self.ids[symbol] = self.counts[event]
        row = dict(
            session=self.day,
            strategy=self.strategy,
            market_ms=point,
            event=event,
            symbol=symbol,
            proposal=self.ids.get(symbol),
            elapsed_s=round(perf_counter() - self.start, 6),
            **fields,
        )
        self.stream.write(json.dumps(row, default=str) + "\n")
        if event in ("cancel", "EXIT", "rejected"):
            self.ids.pop(symbol, None)
        if self.console and (
            self.mode != "dashboard" or event in ("start", "minute", "finish")
        ):
            seconds, ms = divmod(point, 1000)
            clock = f"{seconds // 3600:02}:{seconds // 60 % 60:02}:{seconds % 60:02}.{ms:03}"
            detail = dict(self.counts) if self.mode == "dashboard" else fields
            try:
                print(
                    self.day,
                    clock,
                    self.strategy,
                    event.upper(),
                    symbol or "",
                    f"#{row['proposal']}" if row["proposal"] else "",
                    json.dumps(detail, default=str),
                    file=sys.stderr,
                    flush=True,
                )
            except (OSError, ValueError):
                self.console = False

    def scan(self, point, scan, rows):
        top = tuple(scan.top)
        if top != self.top or self.mode == "trace":
            self.emit(
                point,
                "scanner",
                scanned=len(rows),
                top=top,
                removed=[s for s in self.top or () if s not in top],
                results=rows if self.mode == "trace" else {s: rows[s] for s in top},
                excluded=scan.excluded if self.mode == "trace" else len(scan.excluded),
            )
            self.top = top

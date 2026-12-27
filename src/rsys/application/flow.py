"""Opt-in diagnostics independent of the experiment evidence."""

import gzip
import json
import sys
from collections import Counter, deque
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime
from time import perf_counter, process_time

from rsys.application.dashboard import memory_mb, render


class FlowOptions:
    def __init__(self, mode, symbol=None, strategy=None, event=None, refresh=1):
        self.mode = mode
        self.symbol = symbol
        self.strategy = strategy
        self.event = event
        self.refresh = refresh
        self.scores = {}


@contextmanager
def journals(attempt, mode):
    if not mode:
        yield None
        return
    logs = attempt / "logs"
    logs.mkdir(exist_ok=True)
    with ExitStack() as stack:
        streams = {}
        for name in ("scanner", "evaluations", "proposals", "orders", "positions"):
            streams[name] = stack.enter_context(
                gzip.open(
                    logs / (name + ".jsonl.gz"), "wt", encoding="utf8", compresslevel=1
                )
            )
        for key, name in (
            ("application", "application.log"),
            ("error", "errors.log"),
            ("performance", "performance.jsonl"),
        ):
            streams[key] = stack.enter_context((logs / name).open("w", encoding="utf8"))
        streams["all"] = stack.enter_context(
            (attempt / "flow.jsonl").open("w", encoding="utf8")
        )
        streams["run"] = attempt.name
        streams["options"] = (
            mode if isinstance(mode, FlowOptions) else FlowOptions(mode)
        )
        try:
            yield streams
        except Exception as exc:
            origin = exc.__traceback__
            while origin.tb_next:
                origin = origin.tb_next
            message = (
                json.dumps(
                    {
                        "event": "error",
                        "run": attempt.name,
                        "error": type(exc).__name__,
                        "location": f"{origin.tb_frame.f_code.co_name}:{origin.tb_lineno}",
                        "at": datetime.now(UTC).isoformat(),
                    }
                )
                + "\n"
            )
            for key in ("error", "application", "all"):
                streams[key].write(message)
            raise


def category(event):
    if event == "scanner":
        return "scanner"
    if event in ("evaluation", "no_signal", "skip"):
        return "evaluations"
    if event in ("proposal", "risk", "rejected"):
        return "proposals"
    if event in ("minute", "position"):
        return "positions"
    if event in ("start", "finish", "loading"):
        return "application"
    return "orders"


class ReplayFlow:
    def __init__(self, streams, strategy, day, runner, index, total, arm):
        self.streams = streams
        self.options = streams["options"]
        self.mode = self.options.mode
        self.strategy = strategy
        self.arm = arm or strategy
        self.runner = runner
        self.day = day
        self.index = index
        self.total = total
        self.last_point = 0
        self.start = self.last_refresh = perf_counter()
        self.cpu = process_time()
        self.counts = Counter()
        self.times = Counter()
        self.top = None
        self.leaders = {}
        self.ids = {}
        self.console = True
        self.recent = deque(maxlen=6)
        self.realized = 0

    def matches(self, event, symbol):
        o = self.options
        return (
            (not o.strategy or o.strategy in (self.strategy, self.arm))
            and (
                not o.symbol
                or o.symbol == symbol
                or event == "scanner"
                and o.symbol in self.leaders
            )
            and (not o.event or o.event == event.lower())
        )

    def sample(self, point, clock, event):
        now = perf_counter()
        if (
            event not in ("start", "finish")
            and now - self.last_refresh < self.options.refresh
        ):
            return
        self.last_refresh = now
        elapsed = max(now - self.start, 1e-9)
        speed = max(0, point - self.opening) / 1000 / elapsed
        metrics = {
            "session": self.day,
            "strategy": self.strategy,
            "market_ms": point,
            "elapsed_s": round(elapsed, 5),
            "speed": round(speed, 2),
            "eta_s": round(max(0, self.closing - point) / 1000 / speed, 2)
            if speed
            else None,
            "cpu_pct": round((process_time() - self.cpu) * 100 / elapsed, 1),
            "memory_mb": memory_mb(),
            "stage_seconds": dict(self.times),
            "slowest": max(self.times, key=self.times.get)
            if self.times
            else "warming up",
        }
        self.streams["performance"].write(json.dumps(metrics) + "\n")
        for key in ("all", "application", "performance"):
            self.streams[key].flush()
        c = self.counts
        r = self.runner
        self.options.scores[self.arm] = (
            f"{c['proposal']} {c['rejected']} {len(r.pending_intents)} {c['FILLED']} {c['EXIT']} | {r.portfolio.equity({})} {self.realized}"
        )
        if self.mode == "dashboard" and (
            not self.options.strategy
            or self.options.strategy in (self.arm, self.strategy)
        ):
            self.show(render(self, clock + " " + event.upper(), metrics))

    def show(self, line):
        if self.console:
            try:
                print(line, file=sys.stderr, flush=True)
            except (OSError, ValueError):
                self.console = False

    def emit(self, point, event, symbol=None, **fields):
        t = perf_counter()
        self.last_point = point
        self.counts[event] += 1
        if event == "minute":
            fields["links"] = {s: dict(ids) for s, ids in self.ids.items()}
        if event == "proposal":
            self.ids[symbol] = {
                "proposal": self.counts[event],
                "proposal_id": fields["signal"].get("proposal_id")
                or f"{self.day}-{self.counts[event]}",
            }
        ids = self.ids.get(symbol, {})
        if event == "pending":
            ids["order_id"] = fields["order"]
        if event == "FILLED":
            ids["position_id"] = f"{self.day}-{ids.get('proposal')}-{symbol}"
        if event == "EXIT":
            self.realized += fields["fill"]["net_pnl"] or 0
        row = dict(
            session=self.day,
            run=self.streams["run"],
            arm=self.arm,
            strategy=self.strategy,
            market_ms=point,
            event=event,
            symbol=symbol,
            recorded_at=datetime.now(UTC).isoformat(),
            elapsed_s=round(t - self.start, 6),
            **ids,
            **fields,
        )
        line = json.dumps(row, default=str) + "\n"
        self.streams["all"].write(line)
        self.streams[category(event)].write(line)
        if event in ("FILLED", "EXIT"):
            self.streams["positions"].write(line)
        if event in ("FILLED", "EXIT", "cancel", "rejected"):
            self.streams["application"].write(line)
        if event in ("cancel", "EXIT", "rejected"):
            self.ids.pop(symbol, None)
        seconds, ms = divmod(point, 1000)
        clock = (
            f"{seconds // 3600:02}:{seconds // 60 % 60:02}:{seconds % 60:02}.{ms:03}"
        )
        if self.matches(event, symbol):
            label = f"{clock} {event.upper()} {symbol or ''} #{ids.get('proposal', '')}"
            if category(event) in ("orders", "proposals"):
                self.recent.append(
                    f"{label} {fields.get('reason') or fields.get('fill', {}).get('price') or ''}"
                )
            if self.mode != "dashboard":
                if event == "scanner" and self.options.symbol:
                    fields = {"result": self.leaders[self.options.symbol]}
                self.show(
                    f"{self.day} {self.arm} {label} " + json.dumps(fields, default=str)
                )
        self.times["logging"] += perf_counter() - t
        if event in (
            "start",
            "finish",
            "minute",
            "pending",
            "FILLED",
            "EXIT",
            "cancel",
        ):
            self.sample(point, clock, event)

    def scan(self, point, scan, rows):
        self.scanned = len(rows)
        top = tuple(scan.top)
        self.leaders = {s: rows[s] for s in top}
        if top != self.top or self.mode == "trace":
            self.emit(
                point,
                "scanner",
                scanned=len(rows),
                top=top,
                removed=[s for s in self.top or () if s not in top],
                results=rows if self.mode == "trace" else self.leaders,
                excluded=scan.excluded if self.mode == "trace" else len(scan.excluded),
            )
            self.top = top
        if perf_counter() - self.last_refresh >= self.options.refresh:
            self.sample(
                point,
                f"{point // 3600000:02}:{point // 60000 % 60:02}:{point // 1000 % 60:02}",
                "scan",
            )

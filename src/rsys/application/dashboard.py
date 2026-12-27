"""Process measurements and terminal rendering. No market decisions."""

import os
import shutil
import sys
from pathlib import Path


def memory_mb():
    try:
        if sys.platform == "win32":
            import ctypes as ct
            from ctypes import wintypes as w

            class Counters(ct.Structure):
                _fields_ = [
                    ("cb", w.DWORD),
                    ("faults", w.DWORD),
                    ("peak", ct.c_size_t),
                    ("rss", ct.c_size_t),
                    ("rest", ct.c_size_t * 6),
                ]

            data = Counters()
            data.cb = ct.sizeof(data)
            if ct.windll.psapi.GetProcessMemoryInfo(
                w.HANDLE(-1), ct.byref(data), data.cb
            ):
                return round(data.rss / 1048576, 1)
        else:
            return round(
                int(Path("/proc/self/statm").read_text().split()[1])
                * os.sysconf("SC_PAGE_SIZE")
                / 1048576,
                1,
            )
    except (OSError, ValueError, AttributeError, IndexError):
        pass
    return None


def render(flow, clock, m):
    eta = "estimating" if m["eta_s"] is None else str(m["eta_s"]) + "s"
    lines = [
        f"{flow.day} {clock} ET   Session {flow.index}/{flow.total}   {flow.strategy}",
        f"Replay {m['speed']}x   Session ETA {eta}   CPU {m['cpu_pct']}%   RAM {m['memory_mb']} MB   Slowest measured stage {m['slowest']}",
        f"Cash {flow.runner.portfolio.available_cash}  Reserved {flow.runner.portfolio.reserved_cash}  Scanned {getattr(flow, 'scanned', 0)}",
        "STRATEGY | proposals rejected pending buys exits | equity realized",
    ]
    lines.extend(
        f"{name} | {val}"
        for name, val in flow.options.scores.items()
        if not flow.options.strategy or name == flow.arm
    )
    lines.append("SCANNER   rank symbol price gain RVOL volume")
    limit = (
        max(1, shutil.get_terminal_size().lines - len(lines) - 14)
        if sys.stderr.isatty()
        else len(flow.leaders)
    )
    for i, (s, r) in enumerate(flow.leaders.items(), 1):
        if i > limit and not flow.options.symbol:
            break
        if not flow.options.symbol or flow.options.symbol == s:
            lines.append(
                f"{i:3} {s} {r['price']} {r['gain']} {r['rvol']} {r['volume']}"
            )
    lines.append("POSITIONS   symbol qty entry mark open P&L stop target")
    for s, p in flow.runner.portfolio.positions.items():
        if not flow.options.symbol or flow.options.symbol == s:
            lines.append(
                f"{s} {p.quantity} {p.entry_price} {p.mark} {p.mark * p.quantity - p.basis} {p.stop} {p.target}"
            )
    lines.append("PENDING   symbol shares reserved")
    for s, i in flow.runner.pending_intents.items():
        if not flow.options.symbol or flow.options.symbol == s:
            lines.append(f"{s} {i.proposal.quantity} {i.reserved_cash}")
    lines.append("RECENT ACTIVITY")
    lines.extend(flow.recent)
    if sys.stderr.isatty():
        width, height = shutil.get_terminal_size()
        if len(lines) >= height >= 14:
            lines = (
                lines[: height - 10] + ["… see flow.jsonl for full lists"] + lines[-8:]
            )
        return "\033[H\033[2J" + "\n".join(x[: width - 1] for x in lines)
    return "\n".join(lines)

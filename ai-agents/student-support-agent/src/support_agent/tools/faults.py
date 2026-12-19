"""Simulate tool failures for testing and demos.

Set SUPPORT_AGENT_FAULTS to a comma-separated list of ``tool:mode[:count]``:

    SUPPORT_AGENT_FAULTS="check_timetable:timeout"          # every call times out
    SUPPORT_AGENT_FAULTS="check_fee_status:unavailable:1"   # only the first call fails
    SUPPORT_AGENT_FAULTS="search_policy:crash"              # unexpected exception

Modes: timeout, unavailable, crash, slow (sleeps 3 seconds before running).
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from support_agent.tools.errors import ToolTimeout, TransientToolError
from support_agent.tools.registry import Handler, ToolRegistry

MODES = ("timeout", "unavailable", "crash", "slow")


@dataclass
class Fault:
    tool: str
    mode: str
    remaining: int | None = None


def parse_faults(spec: str) -> list[Fault]:
    faults = []
    for item in filter(None, (part.strip() for part in spec.split(","))):
        parts = item.split(":")
        if len(parts) not in (2, 3) or parts[1] not in MODES:
            raise ValueError(f"Bad fault spec {item!r}; expected tool:mode[:count]")
        faults.append(Fault(parts[0], parts[1], int(parts[2]) if len(parts) == 3 else None))
    return faults


def apply_faults(registry: ToolRegistry, spec: str) -> list[Fault]:
    faults = parse_faults(spec)
    for fault in faults:
        tool = registry.get(fault.tool)
        if tool is None:
            raise ValueError(f"Cannot inject a fault into unknown tool {fault.tool!r}")
        tool.handler = _faulty(tool.handler, fault)
    return faults


def _faulty(handler: Handler, fault: Fault) -> Handler:
    def wrapped(ctx, args):  # type: ignore[no-untyped-def]
        if fault.remaining is not None:
            if fault.remaining <= 0:
                return handler(ctx, args)
            fault.remaining -= 1
        if fault.mode == "timeout":
            raise ToolTimeout(f"{fault.tool} timed out (simulated)")
        if fault.mode == "unavailable":
            raise TransientToolError(f"{fault.tool} is unavailable (simulated)")
        if fault.mode == "crash":
            raise RuntimeError(f"simulated crash inside {fault.tool}")
        time.sleep(3)
        return handler(ctx, args)

    return wrapped

"""Portable parts of the supervised gain/bias runners. No hardware I/O."""
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import tempfile
import time


def atomic_json(path, data):
    """Publish a complete status frame, with bounded Windows sharing-lock retries."""
    path = Path(path)
    payload = json.dumps(data, indent=2, allow_nan=False) + "\n"
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="ascii") as stream:
            stream.write(payload)
        for delay in (0, .05, .10, .20, .40, .80):
            if delay:
                time.sleep(delay)
            try:
                os.replace(tmp, path)
                return
            except PermissionError as exc:
                if getattr(exc, "winerror", None) not in (5, 32, 33) or delay == .80:
                    raise
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


@dataclass(frozen=True)
class Step:
    pair: int
    mode: str
    seconds: float
    cycle_before: bool


def remaining_steps(configurations, manifests, *, deadline, now, tlogic_s, overhead_s):
    """Plan the remaining matched pairs without extending the original deadline.

    Only provide manifests that the caller already verified against stored bytes.
    This does not verify the physical board or authorize an acquisition.
    """
    if deadline.tzinfo is None or now.tzinfo is None:
        raise ValueError("timezone-aware timestamps required")
    if not all(math.isfinite(x) and x > 0 for x in (tlogic_s, overhead_s)):
        raise ValueError("positive measured acquisition and overhead required")
    manifest_list = list(manifests)
    known = {(m["pair_index"], m["trigger_source"]): m for m in manifest_list}
    if len(known) != len(manifest_list):
        raise ValueError("duplicate run-role checkpoint")
    if len({m["run"] for m in manifest_list}) != len(manifest_list):
        raise ValueError("run numbers must remain unique")
    configuration_fields = {"bias_setpoint_v", "hg_gain", "lg_gain"}
    for (i, mode), m in known.items():
        if not 1 <= i <= len(configurations) or mode not in ("PTRG", "TLOGIC"):
            raise ValueError("checkpoint not in plan")
        point = configurations[i - 1]
        if not configuration_fields <= point.keys() or any(m.get(k) != point[k] for k in configuration_fields):
            raise ValueError("checkpoint configuration mismatch")
        if mode == "TLOGIC" and (i, "PTRG") not in known:
            raise ValueError("TLOGIC checkpoint has no verified periodic partner")

    remaining = (deadline - now).total_seconds()
    steps = []
    for i, _ in enumerate(configurations, 1):
        todo = [(mode, seconds) for mode, seconds in (("PTRG", 60.), ("TLOGIC", tlogic_s))
                if (i, mode) not in known]
        if not todo:
            continue
        needed = overhead_s + sum(s for _, s in todo)
        if needed > remaining:
            break
        remaining -= needed
        steps.extend(Step(i, mode, sec, j == 0) for j, (mode, sec) in enumerate(todo))
    return steps

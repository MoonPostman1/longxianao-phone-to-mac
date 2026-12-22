"""The only path from a confirmed task to the macOS helper."""

import asyncio
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

from . import diagnostics
from .config import DATA
from .creation import quick_native, run_creation, stable_home
from .db import OWNER, REASONS

logger = diagnostics.for_module(__name__)


HELPER = DATA / "龙虾脑入会助手.app"
ALLOWED = set(REASONS) | {"pending", "ready", "closed", "home", "form"}
RECEIPT = re.compile(r"(submitted|room_target):([1-9][0-9]{0,8})")
CHECKS = {"check", "room_check", "check_permission", "detail_check", "detail_conflict"}


def native(mode, number=""):
    if mode not in ("status", "probe", "join", "observe"):
        raise ValueError("action")
    if not HELPER.is_dir():
        return "missing"
    tmp = DATA / "tmp"
    tmp.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=tmp) as folder:
        pipe = Path(folder) / "in"
        out = Path(folder) / "out"
        os.mkfifo(pipe, 0o600)
        fd = os.open(pipe, os.O_RDWR | os.O_NONBLOCK)
        try:
            os.write(fd, (number + "\n").encode("ascii"))
            # open -W sometimes returns before a short-lived LaunchServices app writes its output.
            subprocess.run(
                [
                    "/usr/bin/open",
                    "-n",
                    "-g",
                    "-W",
                    "--stdin",
                    str(pipe),
                    "--stdout",
                    str(out),
                    str(HELPER),
                    "--args",
                    mode,
                ],
                timeout=25 if mode == "join" else 8,
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            for _ in range(40):
                if out.is_file():
                    result = out.read_text().strip()
                    if result in ALLOWED or RECEIPT.fullmatch(result):
                        return result
                time.sleep(0.05)
        except (OSError, subprocess.SubprocessError):
            pass
        finally:
            os.close(fd)
    return "check" if mode in ("join", "observe") else "unavailable"


class Mac:
    def __init__(self):
        self.last = 0
        self.value = "unavailable"
        self.lock = asyncio.Lock()
        self.quick_state = None

    async def status(self):
        async with self.lock:
            if not self.last or time.monotonic() - self.last > 2:
                # No OCR, opening windows or clicking in either status check.
                state, self.quick_state = await asyncio.gather(
                    asyncio.to_thread(native, "probe"),
                    asyncio.to_thread(quick_native, "status"),
                )
                self.value = "ready" if state == "home" else state
                self.last = time.monotonic()
            return self.value

    async def __call__(self, mode, number):
        if mode == "quick":
            # Serialize the helper with dashboard probes. Do not launch the
            # action verb until a fresh pair of read-only samples agrees.
            async with self.lock:
                try:
                    blocked = await stable_home()
                    if blocked:
                        return blocked
                    return await asyncio.to_thread(quick_native, mode)
                finally:
                    self.last = 0
        if mode == "verify":
            return await asyncio.to_thread(quick_native, mode)
        return await asyncio.to_thread(native, mode, number)


async def run_meeting(db, mac, task_id, resume=False, interval=1.6):
    """After interruption we may observe, but are never allowed to dispatch again."""
    if db.current(OWNER, task_id).kind == "create":
        return await run_creation(db, mac, task_id, resume, interval)
    mode = "observe" if resume else "join"
    try:
        number = db.prepare(OWNER, task_id, resume)
        if not number:
            return
        uncertain = 0
        submitted = None
        until = 0
        consecutive = 0
        while True:
            try:
                outcome = await mac(mode, number)
            except (OSError, subprocess.SubprocessError, TimeoutError):
                # The action may already have reached Tencent. Only read from now on.
                outcome = "check"
            receipt = RECEIPT.fullmatch(outcome)
            if receipt and receipt[1] == "submitted" and mode == "join":
                # Volatile binding to this single confirmed click. Never reconstructed
                # from a task ID, elapsed time, status probe or a recovered session.
                submitted = receipt[2]
                until = time.monotonic() + 45
                outcome = "pending"
            elif receipt and receipt[1] == "room_target" and mode == "observe":
                if submitted == receipt[2] and time.monotonic() <= until:
                    consecutive += 1
                    outcome = "joined" if consecutive >= 2 else "pending"
                else:
                    submitted = None
                    outcome = "room_check"
            else:
                consecutive = 0
                if outcome not in ("pending", "room_check"):
                    submitted = None
            if outcome == "joined" and mode == "observe":
                db.update(OWNER, task_id, "joined", "joined")
                return
            if mode == "observe" and outcome in (
                "permission",
                "missing",
                "unavailable",
            ):
                outcome = "check_permission"
            # Inconclusive observations change the guidance, never the final result.
            uncertain = (
                uncertain + 1 if mode == "observe" and outcome == "pending" else 0
            )
            if uncertain >= 4:
                outcome = "check"
            if outcome in REASONS and outcome not in CHECKS and outcome != "joined":
                db.update(OWNER, task_id, "failed", outcome)
                return
            if outcome not in CHECKS and outcome != "pending":
                db.update(OWNER, task_id, "check", "check")
                return
            state = "observing" if outcome == "pending" else "check"
            current = db.current(OWNER, task_id)
            if current.ended:
                return
            reason = "" if state == "observing" else outcome
            changed = current.phase != state or current.reason != reason
            if changed and not db.update(OWNER, task_id, state, reason):
                return
            mode = "observe"
            await asyncio.sleep(interval * (2 if outcome == "check_permission" else 1))
            if db.current(OWNER, task_id).ended:
                return
    except Exception:
        logger.exception("meeting_observation_interrupted")
        db.update(OWNER, task_id, "check", "check")

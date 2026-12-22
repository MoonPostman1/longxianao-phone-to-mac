"""A single authorized submit followed by read-only Tencent checks."""

import asyncio
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

from . import diagnostics
from .config import DATA
from .db import OWNER

logger = diagnostics.for_module(__name__)
HELPER = DATA / "龙虾脑建会助手.app"
BEFORE = {
    "create_capture",
    "create_ocr",
    "create_focus",
    "create_busy",
    "create_permission",
    "create_home",
    "create_media",
    "create_login",
}
AFTER = {"create_check", "create_personal", "create_failed", "create_unknown"}
SUBMITTED = re.compile(r"submitted:([1-9][0-9]{0,8})")
NUMBER = re.compile(r"created:([1-9][0-9]{0,8}):([0-9]{9})")


def quick_native(mode):
    if mode not in ("quick", "verify", "status"):
        raise ValueError("unsupported action")
    if not HELPER.is_dir():
        return "create_check" if mode == "verify" else "create_permission"
    # LaunchServices sometimes returns before its child. Use an in-memory pipe,
    # never argv, the clipboard, a screenshot file or a plain-text result file.
    with tempfile.TemporaryDirectory(dir=DATA / "tmp") as folder:
        pipe = Path(folder) / "result"
        os.mkfifo(pipe, 0o600)
        fd = os.open(pipe, os.O_RDWR | os.O_NONBLOCK)
        try:
            subprocess.run(
                [
                    "/usr/bin/open",
                    "-g",
                    "-n",
                    "--stdout",
                    str(pipe),
                    str(HELPER),
                    "--args",
                    mode,
                ],
                timeout=5,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            raw = b""
            deadline = time.monotonic() + (26 if mode == "quick" else 7)
            while time.monotonic() < deadline:
                try:
                    raw += os.read(fd, 128)
                except BlockingIOError:
                    time.sleep(0.05)
                    continue
                if len(raw) > 100:
                    break
                if b"\n" in raw:
                    val = raw.decode("ascii").strip()
                    if mode == "status":
                        if val in ("access", "screen"):
                            return "create_permission"
                        return (
                            val if val in BEFORE | {"ready", "home"} else "unavailable"
                        )
                    if (
                        val in BEFORE | AFTER
                        or SUBMITTED.fullmatch(val)
                        or NUMBER.fullmatch(val)
                    ):
                        return val
                    break
        except (OSError, subprocess.SubprocessError, UnicodeError):
            pass
        finally:
            os.close(fd)
    if mode == "status":
        return "unavailable"
    return "create_unknown" if mode == "quick" else "create_check"


async def stable_home(pause=0.55, attempts=22):
    """Poll only the non-capturing status verb before a single confirmed launch.

    macOS sometimes returns no AX windows for several seconds as the desktop
    changes focus. Never retry a click or proceed on an ambiguous last sample.
    """
    previous = None
    deadline = time.monotonic() + 13
    for n in range(attempts):
        state = await asyncio.to_thread(quick_native, "status")
        if time.monotonic() >= deadline:
            return "create_home"
        if state not in {"home", "ready", "create_home"}:
            return state if state in BEFORE else "create_permission"
        if previous == state and state in {"home", "ready"}:
            return None
        previous = state
        if n + 1 < attempts:
            await asyncio.sleep(pause)
    return "create_home"


async def run_creation(db, mac, task_id, resume=False, interval=1.5):
    try:
        task = db.current(OWNER, task_id)
        if task.kind != "create" or task.ended:
            return
        if resume:
            pid = db.creation_receipt(task_id)
        else:
            if task.phase != "running" or not db.claim_creation(task_id):
                return
            result = await mac("quick", "")
            if result in BEFORE:
                db.update(OWNER, task_id, "failed", result)
                return
            accepted = SUBMITTED.fullmatch(result)
            pid = accepted[1] if accepted else None
            if pid and not db.remember_dispatch(task_id, pid):
                return
        if not pid:
            db.update(OWNER, task_id, "check", "create_unknown")
            return
        previous = None
        reads = 0
        while True:
            task = db.current(OWNER, task_id)
            if task.ended:
                return
            # If the observation is too late, another meeting could have replaced this one.
            if time.time() - task.confirmed > 180:
                db.update(OWNER, task_id, "check", "create_unknown")
                return
            try:
                observation = await mac("verify", "")
            except (OSError, subprocess.SubprocessError, TimeoutError):
                observation = "create_check"
            reads += 1
            if observation in {"create_personal", "create_failed"}:
                db.update(OWNER, task_id, "failed", observation)
                return
            found = NUMBER.fullmatch(observation)
            if found and found[1] != pid:
                db.update(OWNER, task_id, "check", "create_unknown")
                return
            if found and found[2] == previous:
                db.finish_creation(task_id, previous)
                return
            previous = found[2] if found else None
            if reads >= 5 and task.phase != "check":
                db.update(OWNER, task_id, "check", "create_check")
            await asyncio.sleep(interval)
    except Exception:
        logger.exception("quick_meeting_uncertain")
        db.update(OWNER, task_id, "check", "create_unknown")

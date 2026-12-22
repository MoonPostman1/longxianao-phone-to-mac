import os
import secrets
import string
from dataclasses import dataclass, field
from pathlib import Path

from cryptography.fernet import Fernet
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
CONFIG = ROOT / "backend" / ".env"
SAMPLE = CONFIG.with_name(".env.example")
COOKIE = "lx_session"
API = "/api/v1"


@dataclass(frozen=True)
class Settings:
    folder: Path
    secret: bytes = field(repr=False)
    invite: str = field(repr=False)
    url: str
    model: str
    timeout: float
    retries: int
    temperature: float
    max_tokens: int
    hosts: tuple[str, ...]


def load(folder=DATA, hosts=("127.0.0.1:8443", "localhost:8443"), isolated=False):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    config = folder / ".env" if isolated else CONFIG
    if not config.exists():
        if (folder / "meeting.sqlite3").exists():
            raise RuntimeError("本机配置缺失，请先找回对应的 .env。为保护现有任务，未生成新密钥。")
        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
        code = "".join(secrets.choice(alphabet) for _ in range(10))
        try:
            fd = os.open(config, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write(f"APP_SECRET={Fernet.generate_key().decode()}\nINVITE_CODE={code}\n")
        except FileExistsError:
            pass
    raw = dict(dotenv_values(SAMPLE, interpolate=False))
    raw.update(dotenv_values(config, interpolate=False))
    secret = raw["APP_SECRET"].encode()
    Fernet(secret)
    invite = raw["INVITE_CODE"].upper()
    if len(invite) != 10 or not all(c in string.ascii_uppercase + string.digits for c in invite):
        raise ValueError("请检查本机邀请码配置")
    if raw["OLLAMA_URL"] != "http://127.0.0.1:11434" or "cloud" in raw["OLLAMA_MODEL"].lower():
        raise ValueError("仅允许本机模型")
    return Settings(
        folder,
        secret,
        invite,
        raw["OLLAMA_URL"],
        raw["OLLAMA_MODEL"],
        max(1, min(float(raw["MODEL_TIMEOUT"]), 30)),
        min(1, max(0, int(raw["MODEL_RETRIES"]))),
        float(raw["MODEL_TEMPERATURE"]),
        int(raw["MODEL_MAX_TOKENS"]),
        hosts,
    )

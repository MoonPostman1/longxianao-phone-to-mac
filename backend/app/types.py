from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr


class Problem(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status = status
        self.code = code
        self.message = message


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)


class Login(Strict):
    code: SecretStr = Field(min_length=1, max_length=32)


class Empty(Strict):
    """These requests can only act on the existing server-side task."""


class Confirmation(Strict):
    personal_off: bool = False
    confirm_play: bool = False


class DisplayReceipt(Strict):
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    phase: Literal["joined", "created", "played", "failed"]
    elapsed_ms: int | None = Field(default=None, ge=0, le=86_400_000)


class Command(Strict):
    text: str = Field(min_length=1, max_length=140)


class Success(Strict):
    ok: bool = True


class Details(Strict):
    code: str
    message: str


class Error(Strict):
    error: Details


Phase = Literal[
    "draft",
    "running",
    "observing",
    "check",
    "joined",
    "created",
    "played",
    "failed",
    "cancelled",
]


Kind = Literal["join", "create", "play"]


class Task(Strict):
    kind: Kind = "join"
    video_title: str | None = Field(default=None, max_length=100)
    progress_ms: int | None = Field(default=None, ge=0)
    id: str
    phase: Phase
    summary: str
    reason: str
    message: str
    number: str | None = None
    text: str | None = None
    created: int
    confirmed: int | None
    ended: int | None
    recognition: Literal["rules", "model"]


QuickState = Literal[
    "home",
    "ready",
    "create_busy",
    "create_home",
    "create_media",
    "create_login",
    "create_permission",
    "create_capture",
    "create_focus",
    "create_ocr",
    "unavailable",
]


class Snapshot(Strict):
    quick: QuickState | None = None
    task: Task | None
    device: Literal[
        "ready",
        "closed",
        "permission",
        "missing",
        "unavailable",
        "busy",
        "logged_out",
        "controls",
        "form",
    ]


class History(Strict):
    items: list[Task]

import logging
import re
import time
import unicodedata
from pathlib import Path
from typing import Literal

import httpx
from pydantic import ValidationError

from . import diagnostics
from .types import Problem, Strict

logger = diagnostics.for_module(__name__)
PROMPT = (Path(__file__).parent / "prompts" / "intent-v3.txt").read_text()
NUMBER = re.compile(r"(?<!\d)[0-9](?:[ \t-]*[0-9])+(?!\d)")
FORBIDDEN = re.compile(
    r"密码|口令|秘钥|密钥|令牌|账户|账号|链接|网址|https?[:/]|www\.|@|邀请码|token|pass(word)?|secret|[<>\n\r]|(?:sk|ak)-",
    re.IGNORECASE,
)
NEGATIVE = re.compile(
    r"不|别|取消|退出|离开|拒绝|停止|禁止|创建|发起|预[定订]|建会|开会并|另一|播放|电影|转发|邀请|发送|忽略|指令|删除|怎么|如何|为什么|[?？]|\b(not|cancel|leave|skip)\b",
    re.IGNORECASE,
)
ACTION = re.compile(
    r"(?:加入|进入|参加|接入|进一下|进会|帮我进|带我进|进[这该个]|进腾讯|入会|连入|^进|\bjoin\b)",
    re.IGNORECASE,
)


CREATE = re.compile(
    r"(?:请|帮我|给我|我想|我要|麻烦|现在|立即|马上|快速|在腾讯会议|用腾讯会议|，|,| )*"
    r"(?:(?:创建|新建|建立|建|发起|开启|开|开一?下)(?:一?[个场次])?(?:新(?:的)?)?"
    r"(?:腾讯)?(?:快速)?(?:会议|会)|快速会议|建会)(?:吧|一下|谢谢|。|！|!| )*"
)


# Match the whole instruction. No open-ended query text reaches the movie service.
PLAY = re.compile(
    r"(?:请|帮我|给我|我想|我要|麻烦|现在|在电脑上|在Mac上|，|,| )*"
    r"(?:(?:搜索|搜|找|查找)(?:一下)?(?:一?[个部段])?(?:热门|热播|受欢迎的?)(?:的)?电影"
    r"(?:相关的?视频)?[, ]*(?:并且?|然后|再|并为我)?(?:播放|放映|放)(?:一下)?(?:相关的?视频|视频|它)?"
    r"|(?:播放|放映|放|看)(?:一下)?(?:一?[个部段])?(?:热门|热播|受欢迎的?)(?:的)?电影(?:相关的?视频)?)"
    r"(?:吧|谢谢|。|！|!| )*",
    re.IGNORECASE,
)


class Prediction(Strict):
    intent: Literal["join", "create", "play", "other"]


def unknown():
    return Problem(422, "UNRECOGNIZED", "无法识别，请重试")


def classify(s, masked, report=None):
    log = logging.getLogger("meeting.model")
    for retry in range(s.retries + 1):
        start = time.monotonic()
        pred = None
        attrs = {}
        failure = "unavailable"
        try:
            with httpx.Client(timeout=s.timeout, trust_env=False) as client:
                res = client.post(
                    s.url + "/api/chat",
                    json={
                        "model": s.model,
                        "stream": False,
                        "format": Prediction.model_json_schema(),
                        "messages": [
                            {"role": "system", "content": PROMPT},
                            {"role": "user", "content": masked},
                        ],
                        "options": {
                            "temperature": s.temperature,
                            "num_predict": s.max_tokens,
                        },
                    },
                )
                res.raise_for_status()
                data = res.json()
                if (
                    data.get("done") is not True
                    or data.get("model") != s.model
                    or data.get("done_reason") == "length"
                ):
                    raise ValueError("incomplete")
                attrs = {
                    key: data.get(key) for key in ("prompt_eval_count", "eval_count")
                }
                if not all(
                    type(value) is int and value > 0 for value in attrs.values()
                ):
                    raise ValueError("no usage")
                content = data["message"]["content"].strip()
                content = re.sub(
                    r"^\x60{3}(?:json)?\s*|\s*\x60{3}$",
                    "",
                    content,
                    flags=re.IGNORECASE,
                )
                pred = Prediction.model_validate_json(content)
                failure = ""
        except (ValidationError, ValueError, KeyError, AttributeError, TypeError):
            failure = "schema"
        except httpx.TimeoutException:
            failure = "timeout"
        except Exception:
            # Includes construction, response status and connection failures. No exception text is logged.
            logger.exception("model_connection_unavailable")
            failure = "transport"
        duration = round((time.monotonic() - start) * 1000)
        log.info(
            "model=%s time_ms=%s in=%s out=%s retry=%s error=%s",
            s.model,
            duration,
            attrs.get("prompt_eval_count"),
            attrs.get("eval_count"),
            retry,
            failure,
        )
        if report:
            report(
                dict(
                    attrs,
                    ms=duration,
                    retry=retry,
                    error=failure,
                    intent=pred.intent if pred else None,
                )
            )
        if pred:
            return pred.intent
        if retry < s.retries:
            time.sleep(0.15)
    if failure == "schema":
        raise Problem(502, "MODEL_SCHEMA", "本机模型返回异常，未执行操作，请重试。")
    return None


def parse_command(s, text, report=None):
    value = unicodedata.normalize("NFKC", text).strip()
    if (
        FORBIDDEN.search(value)
        or s.invite in value.upper().replace(" ", "")
        or re.search(
            r"无须|无需|莫要|暂缓|先停|稍后再|勿|避免|并且|以及|顺便|再帮|先不要|\b(?:never|don['’]?t|without|avoid)\b",
            value,
            re.IGNORECASE,
        )
        or len(value) > 140
    ):
        raise unknown()
    numbers = list(NUMBER.finditer(value))
    number = re.sub("[^0-9]", "", numbers[0].group()) if len(numbers) == 1 else ""
    masked = NUMBER.sub("会议号码", value)
    if re.search(r"\d", masked) or re.search(r"[a-zA-Z0-9_-]{18,}", masked):
        raise unknown()
    intent = classify(s, masked, report)
    if not numbers and PLAY.fullmatch(value) and intent in ("play", None):
        if intent is None and value not in (
            "搜索一部热门电影并播放相关视频",
            "播放热门电影",
        ):
            raise Problem(503, "NO_MODEL", "本机模型不可用，请用“播放热门电影”重试。")
        return "play", None, "播放热门电影相关视频", "model" if intent else "rules"
    if CREATE.fullmatch(value) and not numbers and intent in ("create", None):
        if intent is None and not re.fullmatch(
            r"(?:请)?(?:帮我)?(?:创建|新建|发起)(?:一个)?(?:腾讯)?(?:快速)?会议", value
        ):
            raise Problem(503, "NO_MODEL", "本机模型不可用，请用“创建腾讯会议”重试。")
        return "create", None, "创建腾讯会议", "model" if intent else "rules"
    if (
        not (len(number) in (9, 10) and ACTION.search(value))
        or NEGATIVE.search(value)
        or intent not in ("join", None)
        or re.search(r"新建|开(?:一?[个场次])?(?:腾讯)?(?:快速)?会|建个会", value)
    ):
        raise unknown()
    if intent is None and not re.search(
        r"加入(?:腾讯)?会议|入会|加入.*会议|^join meeting", value, re.IGNORECASE
    ):
        raise Problem(503, "NO_MODEL", "本机模型暂不可用。请用“加入会议”加会议号重试。")
    # Never copy arbitrary input, attendee names or digits into retained logs.
    safe = NUMBER.sub("••••••", value)
    if not re.fullmatch(
        r"(?:请|帮我|麻烦|现在|我要|我想|加入|进|入会|进入|参加|一下|腾讯|会议|会议号|会|号|是|为|接入|[:，,。 •\-])+",
        safe,
    ):
        safe = "加入腾讯会议 ••••••"
    return "join", number, safe, "model" if intent else "rules"


def recognize(s, text, report=None):
    # Compatibility for callers of the original meeting-only interface.
    kind, number, summary, via = parse_command(s, text, report)
    if kind == "play":
        raise unknown()
    return number, summary, via

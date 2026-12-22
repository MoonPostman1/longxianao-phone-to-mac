"""One confirmed search, one public film, one browser playback attempt."""

import asyncio
import contextlib
import json
import math
import re
import unicodedata
from pathlib import Path
from typing import Literal
from urllib.parse import quote

import httpx
from playwright.async_api import async_playwright
from pydantic import Field, model_validator

from . import diagnostics
from .db import REASONS
from .types import Strict

logger = diagnostics.for_module(__name__)
ORIGIN = "https://archive.org"
LICENSE = "http://creativecommons.org/licenses/publicdomain/"
# Equivalent to searching popular movies within the public classic comedy shelf.
QUERY = (
    'collection:feature_films AND mediatype:movies AND format:"h.264" AND '
    f'(subject:comedy AND year:[1910 TO 1959] AND licenseurl:"{LICENSE}")'
)
PUBLIC_ID = re.compile(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,99}")
FILE_NAME = re.compile(r"[a-zA-Z0-9_][a-zA-Z0-9_ .()-]{0,159}\.mp4")
EXCLUDE = re.compile(
    r"trailer|preview|sample|advert|teaser|promo|commercial|(?:^|\W)ads?\b", re.I
)


def title_of(value):
    if not isinstance(value, str):
        return None
    title = " ".join(unicodedata.normalize("NFKC", value).split())
    if not 1 <= len(title) <= 100 or re.search(
        r"[^\w .,'!()&:?-]|https?:|www\.|\d{5}", title, re.I
    ):
        return None
    return None if EXCLUDE.search(title) else title


class Playback(Strict):
    reason: Literal[
        "played",
        "video_network",
        "video_empty",
        "video_stalled",
        "video_browser",
        "video_interrupted",
    ]
    title: str | None = None
    progress_ms: int | None = Field(default=None, ge=1200, le=60000)

    @model_validator(mode="after")
    def evidence(self):
        if self.reason == "played":
            if (
                not self.progress_ms
                or not self.title
                or title_of(self.title) != self.title
            ):
                raise ValueError("缺少有效播放证据")
        elif self.title is not None or self.progress_ms is not None:
            raise ValueError("未播放不能附加成功证据")
        return self


class NotFound(Exception):
    pass


async def document(client, path, params=None):
    # No cookies, redirect following, URLs from the model or arbitrary response bodies.
    async with client.stream("GET", ORIGIN + path, params=params) as response:
        response.raise_for_status()
        data = bytearray()
        async for chunk in response.aiter_bytes(chunk_size=32768):
            if len(data) + len(chunk) > 1_048_576:
                raise ValueError("响应过大")
            data.extend(chunk)
    body = json.loads(data)
    if not isinstance(body, dict):
        raise ValueError("不是可用的响应")
    return body


def select_item(body):
    result = body["response"]
    rows = result["docs"]
    if (
        not isinstance(rows, list)
        or type(result["numFound"]) is not int
        or result["numFound"] < 0
    ):
        raise ValueError("搜索服务异常")
    for item in rows:
        identifier = item.get("identifier")
        if (
            isinstance(identifier, str)
            and PUBLIC_ID.fullmatch(identifier)
            and ".." not in identifier
        ):
            if title_of(item.get("title")) and not EXCLUDE.search(identifier):
                return identifier
    raise NotFound()


def movie_source(identifier, body):
    meta = body["metadata"]
    if (
        not PUBLIC_ID.fullmatch(identifier)
        or ".." in identifier
        or meta.get("identifier") != identifier
        or meta.get("mediatype") != "movies"
        or meta.get("licenseurl") != LICENSE
        or meta.get("access-restricted-item")
        or body.get("is_dark")
        or meta.get("noindex")
    ):
        raise NotFound()
    title = title_of(meta.get("title"))
    if not title:
        raise NotFound()
    for item in body["files"]:
        name = item.get("name", "")
        if (
            item.get("format") != "h.264"
            or item.get("private")
            or not isinstance(name, str)
            or not FILE_NAME.fullmatch(name)
            or ".." in name
            or EXCLUDE.search(name)
        ):
            continue
        try:
            duration = float(item["length"])
        except (ValueError, TypeError, KeyError):
            continue
        if math.isfinite(duration) and duration >= 600:
            return title, ORIGIN + "/download/" + identifier + "/" + quote(
                name, safe=""
            )
    raise NotFound()


async def search(client, query=QUERY):
    result = await document(
        client,
        "/advancedsearch.php",
        {
            "q": query,
            "fl[]": ["identifier", "title", "downloads"],
            "sort[]": "downloads desc",
            "rows": 10,
            "output": "json",
        },
    )
    identifier = select_item(result)
    metadata = await document(client, "/metadata/" + identifier)
    return movie_source(identifier, metadata)


class MoviePlayer:
    """Owns only the disposable browser opened for this service, never a personal profile."""

    def __init__(self, *, headless=False):
        self.headless = headless
        self.driver = self.browser = self.page = None

    async def close(self):
        page, browser, driver = self.page, self.browser, self.driver
        self.page = self.browser = self.driver = None
        if page:
            with contextlib.suppress(Exception):
                await page.close()
        if browser:
            with contextlib.suppress(Exception):
                await browser.close()
        if driver:
            with contextlib.suppress(Exception):
                await driver.stop()

    async def lookup(self):
        async with httpx.AsyncClient(
            timeout=12, trust_env=False, follow_redirects=False
        ) as client:
            return await search(client)

    async def open_window(self):
        await self.close()
        self.driver = await async_playwright().start()
        self.browser = await self.driver.chromium.launch(
            channel="chrome",
            headless=self.headless,
            chromium_sandbox=True,
            timeout=12000,
            args=["--window-size=1130,800", "--disable-background-networking"],
        )
        self.page = await self.browser.new_page(
            locale="zh-CN",
            no_viewport=True,
            accept_downloads=False,
            service_workers="block",
        )
        await self.page.goto(
            Path(__file__).with_name("player.html").as_uri(), timeout=5000
        )
        await self.page.bring_to_front()

    async def start(self, title, url):
        # Values pass as parameters, never as script text or HTML.
        ms = await self.page.evaluate("arg => window.playFilm(arg)", [title, url])
        if type(ms) is not int or ms < 1200:
            return Playback(reason="video_stalled")
        return Playback(reason="played", title=title, progress_ms=ms)

    async def play(self):
        failure = "video_browser"
        try:
            async with asyncio.timeout(60):
                await self.open_window()
                failure = "video_network"
                title, url = await self.lookup()
                failure = "video_stalled"
                result = await self.start(title, url)
                if result.reason == "played":
                    return result
        except NotFound:
            failure = "video_empty"
        except Exception:
            logger.exception("movie_" + failure)
        if self.page and not self.page.is_closed():
            try:
                await asyncio.wait_for(
                    self.page.evaluate(
                        "msg => window.showFailure(msg)", REASONS[failure]
                    ),
                    2,
                )
            except Exception:
                await self.close()
        else:
            await self.close()
        return Playback(reason=failure)


async def run_playback(db, player, task_id, resume=False):
    if resume:
        # The previous browser may have played frames. Never play the same request again.
        db.finish_playback(task_id, Playback(reason="video_interrupted"))
        return
    if not db.claim_playback(task_id):
        return
    try:
        result = await player.play()
        if not isinstance(result, Playback):
            raise ValueError("播放器返回值无效")
    except Exception:
        logger.exception("playback_interrupted")
        result = Playback(reason="video_interrupted")
    db.finish_playback(task_id, result)

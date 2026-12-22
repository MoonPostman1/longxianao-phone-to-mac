"""Controlled failures for the isolated UI test. No changes to Mac network settings."""

import asyncio
import uuid

import httpx
from app.playback import MoviePlayer, NotFound, QUERY, search


class FailureChecks(MoviePlayer):
    def __init__(self, *, headless=True):
        super().__init__(headless=headless)
        self.actions = []
        self.triggers = []
        self.media_requests = 0

    async def lookup(self):
        if len(self.actions) == 1:
            # A loopback proxy explicitly declines the one public CONNECT.
            # Other clients and all Mac network settings are untouched.
            async def reject(reader, writer):
                try:
                    line = await asyncio.wait_for(reader.readline(), 2)
                    if line.startswith(b"CONNECT archive.org:443 "):
                        self.triggers.append("connection_refused")
                    writer.write(
                        b"HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
                    )
                    await writer.drain()
                finally:
                    writer.close()

            server = await asyncio.start_server(reject, "127.0.0.1", 0)
            async with server:
                proxy = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
                async with httpx.AsyncClient(
                    proxy=proxy, timeout=4, trust_env=False
                ) as client:
                    return await search(client)
        if len(self.actions) == 2:
            # An extra public query constraint yields a genuine empty result.
            async with httpx.AsyncClient(timeout=12, trust_env=False) as client:
                try:
                    return await search(
                        client, QUERY + " AND identifier:nonexistent" + uuid.uuid4().hex
                    )
                except NotFound:
                    self.triggers.append("empty_search")
                    raise
        return await super().lookup()

    async def start(self, title, url):
        if len(self.actions) != 3:
            raise RuntimeError("意外的播放请求")

        async def block(route):
            self.media_requests += 1
            await route.abort("failed")

        await self.page.route("https://archive.org/download/**", block)
        result = await super().start(title, url)
        if self.media_requests:
            self.triggers.append("media_blocked")
        return result

    async def play(self):
        if len(self.actions) >= 3:
            raise RuntimeError("演练超出预期次数")
        self.actions.append("pending")
        result = await super().play()
        self.actions[-1] = result.reason
        return result

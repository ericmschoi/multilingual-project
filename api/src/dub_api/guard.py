"""Checks that apply to every request, before any route runs."""

from __future__ import annotations

from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .errors import ApiError, log, response
from .settings import Settings

SAFE = {"GET", "HEAD", "OPTIONS"}
FORM_OVERHEAD = 1024 * 1024


class Guard:
    """The API has no login, so only this computer's own pages may use it.

    - Unknown Host headers are refused. Another site could otherwise point its own domain at
      127.0.0.1 and read recordings.
    - Changes sent by pages of other sites are refused.
    - Bodies above the limit are refused while they arrive, before they fill the disk.
    - Unexpected errors become a generic message. Details go to the log.
    """

    def __init__(self, app: ASGIApp, settings: Settings):
        self.app, self.settings = app, settings

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        started = False

        async def tracked_send(message: Message) -> None:
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            self._check(scope)
            await self.app(scope, self._limited(receive), tracked_send)
        except ApiError as error:
            refusal = response(error.status_code, error.code, error.message)
            await refusal(scope, receive, send)
        except Exception:
            log.exception("%s %s failed", scope["method"], scope["path"])
            if started:
                raise
            failure = response(500, "internal_error", "Something went wrong. See the server log.")
            await failure(scope, receive, send)

    def _check(self, scope: Scope) -> None:
        headers = Headers(scope=scope)
        host = headers.get("host", "")
        try:
            name = urlsplit(f"//{host}").hostname
        except ValueError:
            name = None
        if name not in self.settings.hosts:
            raise ApiError(403, "forbidden_host", "This address is not allowed.")
        if scope["method"] not in SAFE:
            origin, site = headers.get("origin"), headers.get("sec-fetch-site")
            allowed = {*self.settings.origins, f"{scope['scheme']}://{host}"}
            foreign = origin not in allowed if origin else site == "cross-site"
            if foreign:
                raise ApiError(403, "forbidden_origin", "Other web sites cannot use this API.")
        length = headers.get("content-length", "0")
        if length.isdigit() and int(length) > self.settings.max_upload_bytes + FORM_OVERHEAD:
            raise self._too_large()

    def _limited(self, receive: Receive) -> Receive:
        total = 0

        async def limited() -> Message:
            nonlocal total
            message = await receive()
            total += len(message.get("body", b""))
            if total > self.settings.max_upload_bytes + FORM_OVERHEAD:
                raise self._too_large()
            return message

        return limited

    def _too_large(self) -> ApiError:
        limit = self.settings.max_upload_bytes / 1024**3
        return ApiError(413, "too_large", f"Uploads can be at most {limit:.3g} GB.")

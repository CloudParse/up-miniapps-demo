"""Small HTTP helpers for the CI scripts (standard library only).

Secrets travel in headers and bodies, never in argv. Only https is used, and a redirect is never followed: a redirect
would carry the Authorization header to another address. A development cluster without TLS sets UP_CI_ALLOW_HTTP=true.
A development cluster whose TLS is signed by a local CA sets UP_CI_EXTRA_CA_FILE to that CA (a PEM file the runner mounts): it is
added to the system trust, never replacing it.
"""

import io
import json
import os
import re
import ssl
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

TIMEOUT_SECONDS = 120
MAX_ERROR_TEXT = 200
_SAFE_NAME = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f  ]")


class ApiError(RuntimeError):
    """An HTTP call failed: status 0 means the server could not be reached or the call was refused locally."""

    def __init__(self, status: int, message: str, code: str = "") -> None:
        super().__init__(f"HTTP {status}: {message}" if status else message)
        self.status = status
        # the stable error code of the answer (`code` of the JSON body), empty when the server sent none
        self.code = code


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def _tls_context() -> ssl.SSLContext:
    """The default context, plus the local development CA when the runner mounts one (UP_CI_EXTRA_CA_FILE)."""
    context = ssl.create_default_context()
    extra = os.environ.get("UP_CI_EXTRA_CA_FILE", "")
    if extra:
        try:
            context.load_verify_locations(cafile=extra)
        except (OSError, ssl.SSLError) as error:
            raise ApiError(0, f"UP_CI_EXTRA_CA_FILE cannot be read as a certificate file: {error.__class__.__name__}") from error
    return context


_opener: urllib.request.OpenerDirector | None = None


def _get_opener() -> urllib.request.OpenerDirector:
    """Built on the first call, so that a bad UP_CI_EXTRA_CA_FILE is an ApiError the callers report, not a traceback at import."""
    global _opener
    if _opener is None:
        _opener = urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=_tls_context()))
    return _opener


def check_url(url: str) -> None:
    """Refuse anything but https (http only with UP_CI_ALLOW_HTTP=true, for a local cluster)."""
    scheme = urlsplit(url).scheme
    if scheme == "https" or (scheme == "http" and os.environ.get("UP_CI_ALLOW_HTTP") == "true"):
        return
    raise ApiError(0, "refusing a non-https URL (set UP_CI_ALLOW_HTTP=true only on a local development cluster)")


def _multipart_frame(fields: dict[str, str], file_field: str, filename: str) -> tuple[bytes, bytes, str]:
    """What comes before and after the file content of a multipart/form-data body; names, filename and values are checked, never
    escaped."""
    for name in (*fields, file_field, filename):
        if not _SAFE_NAME.match(name):
            raise ApiError(0, f"refusing the multipart name {name!r}: letters, digits, '.', '_' and '-' only")
    for value in fields.values():
        if _CONTROL.search(value):
            raise ApiError(0, "refusing a multipart value with a control character")
    boundary = uuid.uuid4().hex
    parts: list[bytes] = []
    for name, value in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    parts.append(
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="{file_field}"; filename="{filename}"\r\n'
            "Content-Type: application/octet-stream\r\n\r\n"
        ).encode()
    )
    return b"".join(parts), f"\r\n--{boundary}--\r\n".encode(), f"multipart/form-data; boundary={boundary}"


def multipart(fields: dict[str, str], file_field: str, filename: str, content: bytes) -> tuple[bytes, str]:
    """Encode a multipart/form-data body in memory (small bodies; a file upload uses MultipartFile)."""
    head, tail, content_type = _multipart_frame(fields, file_field, filename)
    return head + content + tail, content_type


class MultipartFile(io.RawIOBase):
    """A multipart/form-data body read from the file as it is sent: the file is never held in memory (a URL build is up to 150 MB).
    `length` is the exact size of the body, for Content-Length. Use it as a context manager: it closes the file."""

    def __init__(self, fields: dict[str, str], file_field: str, path: Path) -> None:
        super().__init__()
        head, tail, self.content_type = _multipart_frame(fields, file_field, path.name)
        self._file = open(path, "rb")  # noqa: SIM115 (closed by close())
        size = os.fstat(self._file.fileno()).st_size
        self.length = len(head) + size + len(tail)
        self._parts: list[Any] = [io.BytesIO(head), self._file, io.BytesIO(tail)]

    def readable(self) -> bool:
        return True

    def read(self, size: int = -1) -> bytes:
        chunks: list[bytes] = []
        while self._parts and (size < 0 or size > 0):
            chunk = self._parts[0].read(size if size > 0 else -1)
            if not chunk:
                self._parts.pop(0)
                continue
            chunks.append(chunk)
            if size > 0:
                size -= len(chunk)
        return b"".join(chunks)

    def close(self) -> None:
        file = getattr(self, "_file", None)  # absent when __init__ refused the names before opening the file
        if file is not None:
            file.close()
        super().close()


_CODE = re.compile(r"^[a-z0-9_]{1,64}$")


def _error_details(raw: bytes, reason: str) -> tuple[str, str]:
    """The server's message, without control characters and cut short (it ends up in a public CI log), and its stable code."""
    message, code = reason, ""
    try:
        body = json.loads(raw)
    except ValueError:
        body = None
    if isinstance(body, dict):
        message = str(body.get("message") or body.get("error") or reason)
        raw_code = body.get("code")
        if isinstance(raw_code, str) and _CODE.match(raw_code):
            code = raw_code
    return _CONTROL.sub(" ", message)[:MAX_ERROR_TEXT], code


def request(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    body: "bytes | MultipartFile | None" = None,
    timeout: int = TIMEOUT_SECONDS,
) -> Any:
    """Send a request and return the decoded JSON answer (None for an empty body). A MultipartFile body is streamed with its
    Content-Length."""
    check_url(url)
    headers = dict(headers or {})
    if isinstance(body, MultipartFile):
        headers["Content-Length"] = str(body.length)
    req = urllib.request.Request(url, data=body, method=method, headers=headers)  # noqa: S310
    try:
        with _get_opener().open(req, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as error:
        with error:
            if 300 <= error.code < 400:
                raise ApiError(error.code, "the server redirected the request; redirects are never followed") from error
            message, code = _error_details(error.read(), error.reason)
            raise ApiError(error.code, message, code) from error
    except urllib.error.URLError as error:
        raise ApiError(0, f"cannot reach {urlsplit(url).netloc}: {error.reason}") from error
    try:
        return json.loads(raw) if raw else None
    except ValueError as error:
        raise ApiError(0, "the server answered with something that is not JSON") from error


def request_json(method: str, url: str, payload: Any = None, *, token: str | None = None) -> Any:
    headers = {"Accept": "application/json"}
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return request(method, url, headers=headers, body=data)

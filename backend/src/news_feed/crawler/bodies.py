import zlib

import httpx

from news_feed.crawler.models import CrawlError, FailureKind

ACCEPTED_ENCODING = "gzip"
GZIP_SIGNATURE = b"\x1f\x8b"
MAX_BODY_BYTES = 5 * 1024 * 1024


async def read_body(response: httpx.Response) -> bytes:
    encoding = response.headers.get("Content-Encoding", "identity").strip().lower()
    if encoding == "identity":
        return await _read_plain(response)
    if encoding == ACCEPTED_ENCODING:
        return await _read_gzip(response)
    raise CrawlError(FailureKind.NOT_PARSEABLE, f"Unsupported compression {encoding!r}")


def is_gzip(content: bytes) -> bool:
    return content.startswith(GZIP_SIGNATURE)


def unpack_gzip(content: bytes) -> bytes:
    unpacked = _Unpacked()
    unpacked.add(content)
    return unpacked.content()


async def _read_plain(response: httpx.Response) -> bytes:
    body = bytearray()
    async for piece in response.aiter_raw():
        body += piece
        _require_within_limit(body)
    return bytes(body)


async def _read_gzip(response: httpx.Response) -> bytes:
    unpacked = _Unpacked()
    async for piece in response.aiter_raw():
        unpacked.add(piece)
        if unpacked.is_complete:
            break
    return unpacked.content()


class _Unpacked:
    def __init__(self) -> None:
        self._decompressor = zlib.decompressobj(zlib.MAX_WBITS | 16)
        self._body = bytearray()

    @property
    def is_complete(self) -> bool:
        return self._decompressor.eof

    def add(self, piece: bytes) -> None:
        room = MAX_BODY_BYTES + 1 - len(self._body)
        try:
            self._body += self._decompressor.decompress(piece, room)
        except zlib.error as error:
            raise CrawlError(FailureKind.NOT_PARSEABLE, "The compressed page is damaged") from error
        _require_within_limit(self._body)

    def content(self) -> bytes:
        if not self.is_complete:
            raise CrawlError(FailureKind.NOT_PARSEABLE, "The compressed page is incomplete")
        return bytes(self._body)


def _require_within_limit(body: bytearray) -> None:
    if len(body) > MAX_BODY_BYTES:
        raise CrawlError(FailureKind.TOO_LARGE, "The page is over 5 MB")

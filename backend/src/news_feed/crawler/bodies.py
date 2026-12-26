import zlib

import httpx

from news_feed.crawler.models import CrawlError, FailureKind

ACCEPTED_ENCODING = "gzip"
MAX_BODY_BYTES = 5 * 1024 * 1024


async def read_body(response: httpx.Response) -> bytes:
    encoding = response.headers.get("Content-Encoding", "identity").strip().lower()
    if encoding == "identity":
        return await _read_plain(response)
    if encoding == ACCEPTED_ENCODING:
        return await _read_gzip(response)
    raise CrawlError(FailureKind.NOT_PARSEABLE, f"Unsupported compression {encoding!r}")


async def _read_plain(response: httpx.Response) -> bytes:
    body = bytearray()
    async for piece in response.aiter_raw():
        body += piece
        _require_within_limit(body)
    return bytes(body)


async def _read_gzip(response: httpx.Response) -> bytes:
    decompressor = zlib.decompressobj(zlib.MAX_WBITS | 16)
    body = bytearray()
    try:
        async for piece in response.aiter_raw():
            body += decompressor.decompress(piece, MAX_BODY_BYTES + 1 - len(body))
            _require_within_limit(body)
            if decompressor.eof:
                return bytes(body)
    except zlib.error as error:
        raise CrawlError(FailureKind.NOT_PARSEABLE, "The compressed page is damaged") from error
    raise CrawlError(FailureKind.NOT_PARSEABLE, "The compressed page is incomplete")


def _require_within_limit(body: bytearray) -> None:
    if len(body) > MAX_BODY_BYTES:
        raise CrawlError(FailureKind.TOO_LARGE, "The page is over 5 MB")

from bs4.dammit import EncodingDetector

CODECS = {
    "utf-8": "utf-8",
    "utf8": "utf-8",
    "tis-620": "cp874",
    "tis620": "cp874",
    "iso-8859-11": "cp874",
    "windows-874": "cp874",
    "cp874": "cp874",
}


def decode_page(content: bytes, header_charset: str | None) -> str:
    page_charset = EncodingDetector.find_declared_encoding(content, is_html=True)
    declared = [CODECS.get((charset or "").lower()) for charset in (header_charset, page_charset)]
    candidates = [codec for codec in declared if codec] or ["utf-8"]
    for codec in candidates:
        try:
            return content.decode(codec)
        except UnicodeDecodeError:
            continue
    return content.decode(candidates[0], errors="replace")

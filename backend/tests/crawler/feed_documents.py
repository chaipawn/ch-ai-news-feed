ARTICLE_URL = "https://www.news.example/a/1"


def rss(*items: str) -> str:
    return (
        '<?xml version="1.0"?>'
        '<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/"'
        ' xmlns:content="http://purl.org/rss/1.0/modules/content/"'
        ' xmlns:dc="http://purl.org/dc/elements/1.1/">'
        f"<channel><title>Example News</title>{''.join(items)}</channel></rss>"
    )


def atom(*entries: str) -> str:
    return (
        '<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">'
        f"<title>Example News</title>{''.join(entries)}</feed>"
    )


def item(*parts: str, link: str = ARTICLE_URL) -> str:
    return f"<item><link>{link}</link>{''.join(parts)}</item>"


def news_sitemap(*entries: str) -> str:
    return (
        '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
        ' xmlns:news="http://www.google.com/schemas/sitemap-news/0.9"'
        ' xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">'
        f"{''.join(entries)}</urlset>"
    )


def news(title: str, *parts: str, link: str = ARTICLE_URL) -> str:
    return (
        f"<url><loc>{link}</loc><news:news><news:title>{title}</news:title></news:news>"
        f"{''.join(parts)}</url>"
    )


def sitemap_index(*children: str) -> str:
    return (
        '<?xml version="1.0"?><sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f"{''.join(children)}</sitemapindex>"
    )

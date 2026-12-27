# Crawler

Given a news site's address and optional rules, the crawler returns its recent articles as structured metadata: title, link, one paragraph, times, author, section, tags, image and custom fields.

It has no database, schedule or screens. Code: `backend/src/news_feed/crawler/`. Tests: `backend/tests/crawler/`.

## Interface

Other modules import only from `news_feed.crawler`.

| `Crawler` method | Does |
|---|---|
| `discover(url)` | Finds the feeds and news sitemaps a site offers, as `Candidate`s |
| `list_articles(candidate, rules)` | Returns `ArticleLink`s, with any metadata the feed or sitemap gives |
| `fetch_article(link)` | Downloads one article page |
| `extract(page, rules)` | Reads an `ExtractedArticle` from a downloaded page, without contacting the site |

Failures are raised as `CrawlError`. Invalid rules are raised as `InvalidRuleError`.

To try a site, run `uv run python -m news_feed.crawler <url>` from `backend/`. It prints every candidate and 3 articles from the first one as JSON.

## Discovering a site

These are tried in order, and every one that lists at least one article is returned:

1. The address itself, if it is a feed or sitemap
2. Feeds advertised in the page's `<link rel="alternate">` (at most 10)
3. `/feed`, `/rss`, `/rss.xml`, `/feed.xml`, `/atom.xml`, `/index.xml`
4. Sitemaps listed in `robots.txt` (at most 10)
5. `/sitemap.xml`, `/news-sitemap.xml`

- An address that can't be fetched fails the whole discovery. Any other address that fails is skipped.
- Once a host asks for a wait of over 60 seconds, it gets no more requests, even through a redirect from another host. Other hosts are still tried. If nothing was found, that failure is raised.
- Discovery usually takes 25 seconds or more, because of the gap between requests.
- If nothing is found, the user can give a feed address, or a listing page with an `article_links` rule.

## Listing articles

- Reads RSS, Atom, news sitemaps, sitemap indexes, and listing pages. Feeds and sitemaps are told apart by content.
- Links are absolute `http` or `https` addresses, without `#fragment`s or repeats. Links to parts of one page count as the same link.
- Only sitemap entries with news data count as articles, so a sitemap of static pages lists nothing.
- At most 5 sitemaps are read from an index, newest first. Among sitemaps with the same date or none, those with `news` in their path come first.
- One failing sitemap in an index doesn't lose the others. A host that asks for a wait of over 60 seconds gets no more requests, but sitemaps on other hosts are still read.
- On a listing page, a matched element without its own link uses the one link inside it. An element with several different links is skipped.

## Extracting an article

Each field uses the first source that gives a usable value, and records which one it was:

1. The source's rule (`rule`)
2. The page's JSON-LD (`json_ld`)
3. Meta tags (`meta`)
4. The feed or sitemap entry (`feed`, `sitemap`)
5. The page itself (`page`): `<h1>` then `<title>` for the title, and the first real paragraph for the excerpt

| Field | Behaviour |
|---|---|
| `url` | The link that was followed |
| `canonical_url` | Only when its host matches the page's, ignoring `www.` |
| `title` | Required. A page without one fails with `missing_title` |
| `excerpt` | Plain text, at most 300 characters, cut without an ellipsis and never through a Thai vowel or tone mark. Text that only repeats the title is skipped |
| `published_at`, `updated_at` | In UTC, with a flag when only a date is given |
| `author` | Several names are joined with commas. Links are skipped |
| `section`, `tags`, `image_url` | Optional |
| `custom` | Values from the source's custom rules |
| `raw_metadata` | The page's JSON-LD and meta tags as JSON, at most 64 KB. Drops the largest entries first |
| `warnings` | Rules that found nothing, or whose value can't be used |

- **Full article text is never returned.** `articleBody`, `text` and strings over 1,000 characters are left out of `raw_metadata`.
- Only the first article described in JSON-LD is used, so values from related stories can't leak in.
- A real paragraph has at least 40 characters and is outside menus, headers, footers, sidebars, forms and figures.
- Dates can be ISO 8601, RFC 822 or Thai, including short months and Buddhist Era years. A time without a zone uses the source's time zone.
- Pages are read as UTF-8, TIS-620 or Windows-874. Any other declared encoding is read as UTF-8.

## Rules

- A `FieldRule` is a CSS selector, an optional attribute (text by default), and one or many values.
- `SourceRules` holds the `article_links` rule, overrides for any built-in field except `url`, custom fields, and the time zone (`Asia/Bangkok` by default).
- Invalid selectors and time zones are rejected when the rule is created, before any request.
- A rule that matches nothing gives a warning, and built-in fields fall back to automatic extraction.
- Values are cut at 1,000 characters, with at most 50 per field.
- Rules are data only: no code, scripts or regular expressions.

## Fetching safely

- Only `http` and `https`, on ports 80 and 443.
- Every request, including redirects and `robots.txt`, connects only to a public address, checked after the name is resolved. If any address of a host isn't public, the host is refused.
- Proxy settings from the environment are ignored.
- At most 5 redirects, 5 MB per response after decompression, and 15 seconds per response. Only gzip compression is accepted.
- XML is read without external entities or network access.

## Fetching politely

- One request at a time per host, starting at least 2 seconds apart, or longer if `Crawl-delay` asks. A delay over 60 seconds is reported as `robots_disallowed`.
- `robots.txt` is respected, and reused for 10 minutes per scheme and host. A 4xx answer allows crawling, except a 429 asking for a wait of over 60 seconds. A 5xx answer, or none, stops the crawl.
- Timeouts, 429 and 503 are retried at most twice, after any `Retry-After`. A wait of over 60 seconds is reported instead.
- The `User-Agent` is honest and generic. The crawler never works around paywalls, logins or bot blocking.

## Failures

`CrawlError.kind` is one of:

| Kind | Means |
|---|---|
| `blocked_address` | Not a public address, a refused scheme or port, or a malformed address |
| `robots_disallowed` | `robots.txt` refuses the page, or asks for too long a delay |
| `timeout` | The site took too long |
| `unreachable` | Failed name lookup, connection or certificate, or `robots.txt` can't be read |
| `http_error` | An error status, or too many redirects |
| `too_large` | Over 5 MB |
| `not_parseable` | Not the expected kind of content, or a link rule that found nothing |
| `missing_title` | The page has no title |

A failed article never affects the others. `host` names the host that gave an error status, which after a redirect may not be the one requested. If `retry_after_seconds` is over 60, the caller should stop the whole source, because the crawler stops only that request.

## Lasting decisions

| Decision | Why |
|---|---|
| Our own `httpx` transport over an `httpcore` pool | The address must be checked at connection time, and `httpx` has no option for that. Certificates are still checked against the host name |
| Redirects are followed by our code, not `httpx` | Each hop needs the address, port, `robots.txt` and request-gap checks |
| Our own address checks on top of Python's `is_global` | `is_global` alone accepts multicast and some IPv6 forms of internal addresses |
| `feedparser` is given only a byte stream | Given text or bytes, it first tries to open them as a file or address, so a hostile feed could read a local file |
| Feed dates are parsed from the original text | `feedparser` gives no date for a time without a zone |
| Protego reads `robots.txt` | Python's own parser gets wildcards and longest matches wrong |
| `Crawler` takes a `Network` and a `Clock` | Tests replace only these two, so they use no internet and never wait |
| Fixtures are hand-written, and sample sites are never named | The repository is public and the site owners haven't been asked |

## Limits

- Pages that need JavaScript aren't supported.
- Metadata is trusted as published. If a site's own metadata is wrong, a rule for that field corrects it.

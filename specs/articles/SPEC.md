# Articles

Stores article metadata, and lets a person browse and search it, newest first. Each article is a headline, one paragraph and a link to the original site. This module also holds the shared app: the web server, the database, the web app and the Docker start.

Code: `backend/src/news_feed/articles/` and `frontend/src/articles/`. Tests: `backend/tests/articles/`, and next to the frontend code.

## Interface

Other modules import only from `news_feed.articles`.

| `Articles` method | Does |
|---|---|
| `put_source(source)` | Adds a source's id and name, or renames it |
| `list_sources()` | Returns every source, by name |
| `unseen(links)` | Returns the links that no saved article was found under |
| `save(source_id, articles)` | Saves the new articles and returns how many were added |
| `newest_found_at()` | Returns when the newest article was found, or nothing when none are saved |
| `list_articles(query)` | Returns one `ArticlePage`: the articles, and `next_cursor` if there are more |

| Endpoint | Does |
|---|---|
| `GET /api/articles?source=&tag=&since=&until=&q=&cursor=&limit=` | Lists and searches, through `list_articles` |
| `GET /api/article-sources` | Lists the sources |

Raw metadata is saved, but neither the interface nor the API returns it.

## The app

- The same process serves AI agents at `/mcp`. See [agent access](../agent-access/SPEC.md).
- One process serves the web app at `/` and the API under `/api`. `docker compose up` starts it at `http://localhost:8000`, published on `127.0.0.1` only.
- The database is `data/news-feed.db` in the folder the app is run from. In Docker it is in a volume, which `docker compose down -v` deletes.
- Migrations are numbered SQL files, applied in order at startup. Each one runs in a transaction with its version number. If one fails, the app doesn't start.
- A request whose `Host` isn't `localhost:8000` or `127.0.0.1:8000` is refused. So is a request that changes data with any other `Origin`. Both are a 403.
- API errors have the shape `{"error": {"code", "message"}}`. An invalid value is a 422 with the code `invalid_request`. A path the API doesn't have is a 404, also when only the method is wrong.

## Saving

- An article link must be `http` or `https`. Otherwise `save` raises `InvalidArticleError` and saves nothing from that call. An unusable canonical or image link is dropped, and the article is kept.
- Every link an article was found under is remembered. An article is a repeat if its canonical link, or its link when it has none, is already remembered.
- Links are compared without their `#fragment`, `utm_*`, `fbclid` and `gclid`. Everything else counts, including the order of parameters and a final `/`. The saved link is kept as it was found.
- Saving a repeat changes nothing, and the article stays with the source that found it first. The same story on two sites is two articles.
- Articles are kept forever. The full text is never stored.

## Order

Newest first, by a sort time fixed when the article is saved:

1. The published time
2. With only a date: the time first seen if that is the same day in `Asia/Bangkok`, otherwise the start of the published day
3. With no date, or one in the future: the time first seen

Articles with the same sort time are ordered by id, the last saved first.

## Listing and searching

- Filters are sources, tag and time range, and they work together. The API takes one source. A tag must match one of the article's tags or its section exactly.
- The time range uses the sort time. It includes `since` and excludes `until`. Times need an offset.
- Every word of the search text must be in the title, excerpt, tags or section. Upper and lower case are the same for English. Words can be parts of longer words.
- Search text is always plain text, never search syntax, and at most 500 characters.
- Pages hold 30 articles by default and at most 100. New articles saved between pages never cause a skip or a repeat.
- An invalid limit, cursor or search text raises `InvalidQueryError`. An unknown source or tag gives an empty page.

## Feed page

- Each article shows its title, source, time, excerpt, tags and image. Custom fields are under "Details". Missing parts are left out.
- The title opens the original site in a new tab, without a referrer.
- Times use the browser's time zone. An article with only a date shows its day in `Asia/Bangkok` and no time. One without a published time shows "Found" and the time first seen.
- The address holds the filters as `source`, `tag` and `q`, so reload and Back work. Clicking a tag or source, choosing a source, or searching with Enter adds one history entry.
- Active filters are listed, and each can be removed.
- "Load more" adds the next page. If it fails, the articles stay and the button becomes "Try again".
- Loading, no articles yet, no matching articles, and errors each have their own state.
- Text from sites is always shown as plain text. Images load without a referrer, and a broken one is hidden.
- Focus is never lost: after "Load more" it moves to the first article added, and after filtering from an article or removing a filter it moves to the filter area.
- The page follows the system's light or dark setting. It works by keyboard and at 320 px wide, and is meant to meet WCAG 2.2 AA.

## Lasting decisions

| Decision | Why |
|---|---|
| Remember every link of an article | `sources` knows only the link before fetching. Without this, an article with a different canonical link would be fetched on every refresh |
| `trigram` search index, and `LIKE` for words under 3 characters | SQLite's default tokenizer found none of 6 Thai queries, and `trigram` can't match shorter words |
| Each page marker (cursor) has a checksum | An agent may copy a marker wrongly. Without a checksum, some wrong markers would skip or repeat articles |
| Page by sort time and id, not by offset | Articles saved between pages can't cause a skip or a repeat |
| Raw metadata in its own table | It can be 64 KB per article, and listing never needs it |
| Tags as JSON in the article row | Fast enough with 100,000 articles, so a tag table isn't needed |
| Our own `Host` and `Origin` check | Starlette's `TrustedHostMiddleware` ignores the port |
| The database path and the clock are passed to `create_app` | Tests use a temporary database and a fixed time |
| Filters are kept in the address by a small hook, with no router | There is only one page |
| `@ui-sdk/core` and `@ui-sdk/react` are pinned to one exact version | They are in beta, and must match |
| No agent bridge in the web page | Agents use the MCP tool |

## Limits

- If a site gives every article the same canonical link, only the first is saved.
- A date-only article from a source east of Bangkok counts, and is shown, as the day before.
- The tag filter also matches sections, which cards don't show.
- The port is fixed at 8000.

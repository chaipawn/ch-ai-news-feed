# News Feed for Agents

*Working title. Drafted 2026-12-26.*

## Problem Statement

How might we let someone follow the news sites they care about in one place, readable by both them and their AI agent, even when those sites don't offer an obvious feed?

**User:** a developer who runs the app on their own machine and already uses an AI agent. The first user is the project author.

**v1 succeeds when:**

- 7 of the 8 sample URLs work, using a pasted feed URL where needed.
- The agent can answer "what's new in Thai business news today?" from the feed, with links to the articles.
- A reviewer can start the app with one command.

## Recommended Direction

A local-first web app with three parts:

1. **Sources:** paste a URL, and the app looks for an advertised feed, then common feed addresses, then a news sitemap. The user previews and confirms, or pastes a feed or sitemap URL.
2. **Collection:** scheduled fetching, deduplication, retries and full-text extraction.
3. **Reading:** a web feed for people and a read-only MCP endpoint over HTTP for agents, both using the same search logic.

The hook is the agent access. The engineering depth is in discovery and collection.

## Key Assumptions to Validate

- [ ] **Extraction works on Thai news in general.** Test 10 articles per site; so far one from each has been tested.
- [ ] **The agent can connect to a local HTTP MCP server.** Try a one-tool prototype first.
- [ ] **Search works for Thai**, which has no spaces between words. Test real queries before choosing a search method.
- [ ] **This is preferable to asking an agent to search the web.** Use it daily for two weeks.

## MVP Scope

- Add, edit, remove and preview sources
- Scheduled refresh, plus a "refresh now" button
- Feed with source filter and search
- Last success or error shown for each source
- MCP tools: `search_articles`, `get_article`, `list_sources`
- **Safety:** block internal network addresses, listen only on localhost, check `Origin`, respect `robots.txt`, limit request rates, and mark article text as untrusted

## Not Doing (and Why)

- **WebMCP:** planned for v2, as the API is still experimental
- **CSS rules for sites without a feed or usable sitemap:** too much work for one site
- **JavaScript rendering:** none of the tested articles needed it
- **Accounts and public hosting:** it's a single-user local app, and republishing full articles raises copyright issues
- **Built-in AI summaries:** the user's agent does this
- **MCP tools that change data:** risky while agents are reading untrusted text

## Open Questions

- Which tech stack?
- Which agent do we test with first?
- How long should articles be kept?
- What is the project's name?

## Evidence: Sample Site Check (2026-12-26)

Eight sample URLs were checked, using `trafilatura` on plain HTML without a browser. The sites are not named here because their owners have not been asked.

- **Finding new articles:** six had a feed, one had only a news sitemap, and one had neither in a usable form.
- **Extracting text:** one article was tested for seven of the eight URLs, giving 242 to 10,882 characters. The shortest was a community post.

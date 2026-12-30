# Agent access

Lets a person's own AI agent list the articles the app has collected, so it can answer questions like "what's new in Thai business news today?" with a link to each original.

It works when the answer includes the matching articles for the day asked about, and nothing from outside the feed.

Code: `backend/src/news_feed/agent_access/`. Tests: `backend/tests/specs/` and `backend/tests/agent_access/`. Setup: [README](../../README.md).

Rules and examples: [listing-articles.feature](listing-articles.feature). How articles are saved, dated, ordered and searched: [articles](../articles/SPEC.md).

## Out of scope

- Getting one article: the app stores no full text, so the list already returns everything useful.
- A separate list of sources: an unknown source name is answered with the names that exist.
- A tag filter: search already covers tags and sections.
- The app deciding what counts as "business": the agent chooses by meaning.
- Raw metadata: it is large and not useful to the agent.
- Exact times and open-ended ranges: a range that ends `today` covers "since Monday", and each article shows its time.
- Changing anything, such as adding a source or starting a refresh.
- Agents on other computers or in the cloud, and passwords.
- Telling a stopped collector from a quiet day: this needs the collection module.

## Lasting decisions

| Decision | Why |
|---|---|
| Agents connect through MCP, over HTTP, in the app's existing process | MCP is the standard way for agents to call tools, and the app stays one process with one address |
| The agent and the feed page get articles from the same `list_articles` in `articles` | For the same filters, both give the same articles in the same order |
| The app works out "today" and day limits in `Asia/Bangkok` | Agents often have the wrong date or time zone |
| Sources are chosen by name, not id | People and agents say names, and an unknown id gives an empty list that looks like "no news" |
| Article text is shown unchanged, with a warning | Hiding suspicious text would miss some, and could hide real news |
| Mistakes are refused, never corrected | A corrected request could answer a different question without the agent knowing |
| The MCP library's low-level `Server`, not its `MCPServer` | `MCPServer` ignores inputs that don't exist, and adds its own words before each refusal |
| No MCP sessions | With sessions, agents on the older MCP protocol fail after the app restarts |
| Replies are plain text, with the app's own words in a separate part before the articles | An article's text is harder to mistake for the app's words |

## Targets

- With 100,000 articles saved, a reply with 30 articles takes under 1 second.
- Claude Code connects using the README steps alone, and answers the question above from made-up articles.

## Limits

- An agent that can search the web may add news from outside the feed. The app can't prevent this.
- An agent that leaves out its other inputs when it asks for the next page gets different articles. The days covered in the reply can show this.
- The warning lowers the risk of an agent following text in an article, but can't remove it.
- An agent that asks for `today` and reads the next page after midnight in Bangkok gets the new day. The dates in the reply show this.

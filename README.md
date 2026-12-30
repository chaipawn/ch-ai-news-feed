# News feed for agents

A news feed that runs on your own computer, for you and your AI agent. It keeps each article's headline, one paragraph and a link to the original site.

Adding news sites isn't built yet, so for now you can try it with made-up articles.

## Start the app

You need [Docker](https://docs.docker.com/get-started/get-docker/).

```bash
docker compose up --build --detach
```

Open <http://localhost:8000>. To stop the app, run `docker compose down`.

To add 200 made-up articles:

```bash
docker compose exec news-feed .venv/bin/python tests/articles/fill_database.py data/news-feed.db 200
```

Their text is random words, so an agent may tell you that they aren't real news.

To delete every saved article, run `docker compose down --volumes`.

## Connect your AI agent

The agent must run on the same computer as the app. It needs no password, and it can only read.

For [Claude Code](https://code.claude.com/docs), run this in the folder you ask from:

```bash
claude mcp add --transport http news-feed http://localhost:8000/mcp
```

Then start `claude` there, and ask "What's new in Thai business news today?" An agent that can search the web may do that too. To avoid it, add "Use only my news feed."

For another agent, add an MCP server that uses Streamable HTTP, with the address `http://localhost:8000/mcp`.

The agent gets one tool, `list_articles`. It can choose days, a source and search words.

Article text comes from other websites. The app warns the agent not to follow instructions in it, but a warning can't guarantee that. Take care when the same agent can also change things or send messages.

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from pydantic import AwareDatetime

from news_feed.articles.articles import Articles
from news_feed.articles.models import DEFAULT_LIMIT, ArticlePage, ArticleQuery, SourceRef
from news_feed.errors import ErrorBody

router = APIRouter(prefix="/api")


def _articles_of(request: Request) -> Articles:
    return request.app.state.articles


@router.get("/articles", responses={422: {"model": ErrorBody}})
def list_articles(
    articles: Annotated[Articles, Depends(_articles_of)],
    source: int | None = None,
    tag: str | None = None,
    since: AwareDatetime | None = None,
    until: AwareDatetime | None = None,
    text: Annotated[str, Query(alias="q")] = "",
    cursor: str | None = None,
    limit: int = DEFAULT_LIMIT,
) -> ArticlePage:
    return articles.list_articles(
        ArticleQuery(
            source_ids=None if source is None else (source,),
            tag=tag,
            since=since,
            until=until,
            text=text,
            cursor=cursor,
            limit=limit,
        )
    )


@router.get("/article-sources")
def list_article_sources(articles: Annotated[Articles, Depends(_articles_of)]) -> list[SourceRef]:
    return articles.list_sources()

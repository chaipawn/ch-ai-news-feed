from typing import Annotated

from fastapi import APIRouter, Depends, Request

from news_feed.articles.articles import Articles
from news_feed.articles.models import SourceRef

router = APIRouter(prefix="/api")


def _articles_of(request: Request) -> Articles:
    return request.app.state.articles


@router.get("/article-sources")
def list_article_sources(articles: Annotated[Articles, Depends(_articles_of)]) -> list[SourceRef]:
    return articles.list_sources()

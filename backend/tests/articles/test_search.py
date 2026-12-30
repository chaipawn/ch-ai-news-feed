from dataclasses import replace

import pytest

from articles.made_up_articles import ARTICLE, SOURCE
from news_feed.articles import ArticleQuery, Articles, InvalidQueryError, NewArticle, SourceRef


def article(
    title: str,
    excerpt: str | None = None,
    tags: tuple[str, ...] = (),
    section: str | None = None,
) -> NewArticle:
    return replace(
        ARTICLE,
        url=f"https://www.news.example/{title}",
        title=title,
        excerpt=excerpt,
        tags=tags,
        section=section,
    )


def titles(articles: Articles, text: str) -> list[str]:
    return [article.title for article in articles.list_articles(ArticleQuery(text=text)).articles]


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("ดอกเบี้ย", ["ธนาคารกลางคงดอกเบี้ยนโยบาย"]),
        ("งบ", ["สภาผ่านงบประมาณปีหน้า"]),
        ("ปี", ["สภาผ่านงบประมาณปีหน้า"]),
        ("ก", ["ธนาคารกลางคงดอกเบี้ยนโยบาย"]),
        ("งบ ประมาณ", ["สภาผ่านงบประมาณปีหน้า"]),
        ("ประมาณ งบ สภา", ["สภาผ่านงบประมาณปีหน้า"]),
        ("งบ ดอกเบี้ย", []),
        ("หุ้น", []),
        ("หม", []),
    ],
)
def test_finds_thai_words_inside_unspaced_text(
    articles: Articles, text: str, found: list[str]
) -> None:
    articles.save(SOURCE.id, [article("ธนาคารกลางคงดอกเบี้ยนโยบาย"), article("สภาผ่านงบประมาณปีหน้า")])

    assert titles(articles, text) == found


@pytest.mark.parametrize("text", ["Central", "central", "CENTRAL", "ai", "AI", "Ai central"])
def test_finds_english_words_in_either_case(articles: Articles, text: str) -> None:
    articles.save(SOURCE.id, [article("Central bank tries AI"), article("Sport")])

    assert titles(articles, text) == ["Central bank tries AI"]


@pytest.mark.parametrize(
    "text", ["headline", "paragraph", "budget", "economy", "ฝน", "ลม", "ฟ้า", "ดิน"]
)
def test_searches_title_excerpt_tags_and_section(articles: Articles, text: str) -> None:
    match = article("headline ฝน", "paragraph ลม", ("other", "budget ฟ้า"), "economy ดิน")
    articles.save(SOURCE.id, [match, article("unrelated")])

    assert titles(articles, text) == ["headline ฝน"]


def test_finds_words_spread_across_fields(articles: Articles) -> None:
    articles.save(
        SOURCE.id,
        [
            article("headline", "paragraph งบ", ("budget",), "economy"),
            article("headline only"),
        ],
    )

    assert titles(articles, "economy headline งบ budget") == ["headline"]


def test_does_not_join_the_end_of_one_field_to_the_start_of_the_next(articles: Articles) -> None:
    articles.save(SOURCE.id, [article("news", "paper", ("ab", "cd"))])

    assert titles(articles, "newspaper") == []
    assert titles(articles, "bc") == []


def test_does_not_search_other_fields(articles: Articles) -> None:
    articles.save(
        SOURCE.id, [replace(article("any"), author="somchai", custom={"place": ("bangkok",)})]
    )

    assert titles(articles, "somchai") == []
    assert titles(articles, "bangkok") == []


@pytest.mark.parametrize(
    ("text", "title"),
    [
        ('"big"', 'the "big" one'),
        ('"', 'the "big" one'),
        ("'s", "bank's plan"),
        ("bank's", "bank's plan"),
        ("100%", "up 100% today"),
        ("0%", "up 100% today"),
        ("%", "up 100% today"),
        ("snake_case", "snake_case name"),
        ("e_", "snake_case name"),
        ("star*", "a star* name"),
        ("*", "a star* name"),
        ("OR", "this OR that"),
        ("NEAR", "NEAR the river"),
        ("NEAR(river", "NEAR(river bank)"),
        ("title:", "title: colon"),
        ("back\\slash", "back\\slash here"),
        ("\\", "back\\slash here"),
        ("-minus", "a -minus sign"),
        ("(", "a (bracket"),
        ("^", "a ^caret"),
        ("--", "a -- comment"),
    ],
)
def test_treats_special_characters_as_plain_text(articles: Articles, text: str, title: str) -> None:
    articles.save(SOURCE.id, [article(title), article("unlikely", tags=("a", "b"))])

    assert titles(articles, text) == [title]


@pytest.mark.parametrize(
    "text", ["river OR plain", "NOT plain", "pla*", "p%n", "pl_in", "p_", "title:plain"]
)
def test_never_reads_text_as_search_syntax(articles: Articles, text: str) -> None:
    articles.save(SOURCE.id, [article("plain words")])

    assert titles(articles, text) == []


@pytest.mark.parametrize("text", ["", "   ", "\n\t", "\0"])
def test_lists_everything_when_there_are_no_words(articles: Articles, text: str) -> None:
    articles.save(SOURCE.id, [article("any")])

    assert titles(articles, text) == ["any"]


@pytest.mark.parametrize("text", ["plain\0words", "  plain \n words  ", "plain\u3000words"])
def test_splits_words_at_any_blank_or_unprintable_gap(articles: Articles, text: str) -> None:
    articles.save(SOURCE.id, [article("words that are plain")])

    assert titles(articles, text) == ["words that are plain"]


def test_accepts_500_characters_of_words(articles: Articles) -> None:
    articles.save(SOURCE.id, [article("any")])

    assert titles(articles, "an " * 166 + "an") == ["any"]


def test_refuses_more_than_500_characters(articles: Articles) -> None:
    with pytest.raises(InvalidQueryError, match="500"):
        articles.list_articles(ArticleQuery(text="a" * 501))


def test_searches_together_with_filters(articles: Articles) -> None:
    articles.put_source(SourceRef(2, "Evening News"))
    articles.save(
        SOURCE.id, [article("budget one", tags=("Tech",)), article("budget two", tags=("Sport",))]
    )
    articles.save(2, [article("budget three", tags=("Tech",))])

    page = articles.list_articles(ArticleQuery(text="budget", tag="Tech", source_ids=(SOURCE.id,)))

    assert [article.title for article in page.articles] == ["budget one"]


@pytest.mark.parametrize("text", ["budget", "งบ"])
def test_searches_across_pages(articles: Articles, text: str) -> None:
    articles.save(
        SOURCE.id,
        [article("budget งบ 1"), article("other"), article("budget งบ 2"), article("budget งบ 3")],
    )

    first = articles.list_articles(ArticleQuery(text=text, limit=2))
    second = articles.list_articles(ArticleQuery(text=text, limit=2, cursor=first.next_cursor))

    assert [article.title for article in first.articles] == ["budget งบ 3", "budget งบ 2"]
    assert [article.title for article in second.articles] == ["budget งบ 1"]
    assert second.next_cursor is None


def test_does_not_add_a_repeat_to_the_search(articles: Articles) -> None:
    articles.save(SOURCE.id, [ARTICLE])

    articles.save(SOURCE.id, [replace(ARTICLE, title="changed headline")])

    assert titles(articles, "changed") == []

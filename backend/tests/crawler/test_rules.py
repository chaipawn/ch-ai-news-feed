import pytest

from news_feed.crawler import BuiltInField, FieldRule, InvalidRuleError, SourceRules


@pytest.mark.parametrize(
    "selector",
    ["h1", "article > p.lead", 'a[href*="/tag/"]', "p:not(.ad):first-of-type", "h1, h2"],
)
def test_accepts_a_valid_selector(selector: str) -> None:
    assert FieldRule(selector).selector == selector


@pytest.mark.parametrize("selector", ["", "   ", "div[", "p >", "a:no-such-pseudo", "..x"])
def test_refuses_an_invalid_selector_and_names_it(selector: str) -> None:
    with pytest.raises(InvalidRuleError) as refusal:
        FieldRule(selector)

    assert repr(selector) in str(refusal.value)


def test_rules_hold_article_links_overrides_and_custom_fields() -> None:
    links = FieldRule("h2 a", attribute="href", many=True)
    title = FieldRule("h1")
    topic = FieldRule(".topic")

    rules = SourceRules(
        article_links=links, overrides={BuiltInField.TITLE: title}, custom={"topic": topic}
    )

    assert rules.article_links == links
    assert rules.overrides[BuiltInField.TITLE] == title
    assert rules.custom["topic"] == topic


def test_uses_bangkok_time_by_default() -> None:
    assert SourceRules().timezone == "Asia/Bangkok"


def test_accepts_a_known_time_zone() -> None:
    assert SourceRules(timezone="Europe/London").timezone == "Europe/London"


@pytest.mark.parametrize("timezone", ["Asia/Nowhere", "", "../etc/passwd", "/etc/passwd", "Asia"])
def test_refuses_an_unknown_time_zone_and_names_it(timezone: str) -> None:
    with pytest.raises(InvalidRuleError) as refusal:
        SourceRules(timezone=timezone)

    assert repr(timezone) in str(refusal.value)

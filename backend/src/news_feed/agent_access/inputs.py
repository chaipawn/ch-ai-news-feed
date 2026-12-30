from collections.abc import Iterable
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field
from pydantic_core import PydanticKnownError

from news_feed.articles import DEFAULT_LIMIT, MAX_LIMIT, InvalidQueryError


def _refuse_true_and_false(value: object) -> object:
    if isinstance(value, bool):
        raise PydanticKnownError("int_type")
    return value


class Inputs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    first_day: str | None = Field(
        default=None,
        description="The first day to list, in Bangkok: today, or a date like 2026-12-30."
        " On its own, it lists that one day. Leave it out for all days.",
    )
    last_day: str | None = Field(
        default=None,
        description="The last day to list, included: today, or a date like 2026-12-30."
        " Needs first_day.",
    )
    source: str | None = Field(
        default=None,
        description="Only articles from the source with this name, in upper or lower case."
        " A name that doesn't exist is answered with the names that do.",
    )
    search: str = Field(
        default="",
        description="Only articles with every one of these words in the headline, paragraph, tags"
        " or section. At most 500 characters.",
    )
    limit: Annotated[int, BeforeValidator(_refuse_true_and_false)] = Field(
        default=DEFAULT_LIMIT, description=f"How many articles to list, from 1 to {MAX_LIMIT}."
    )
    next_page: str | None = Field(
        default=None,
        description="The next_page marker from the earlier reply, unchanged. Repeat the other"
        " inputs of that request with it.",
    )


def refuse_unknown_inputs(names: Iterable[str]) -> None:
    for name in names:
        if name not in Inputs.model_fields:
            known = ", ".join(Inputs.model_fields)
            raise InvalidQueryError(f"There is no input called {name}. The inputs are: {known}.")

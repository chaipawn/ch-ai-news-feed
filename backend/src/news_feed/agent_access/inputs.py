from pydantic import BaseModel, ConfigDict, Field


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

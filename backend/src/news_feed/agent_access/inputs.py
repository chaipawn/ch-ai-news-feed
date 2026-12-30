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

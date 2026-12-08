"""The rules for one scheme file (data/schemes/<id>.json), written as pydantic models.

Each class describes one part of the JSON. pydantic checks a file against these classes and
reports every problem with its exact location, for example "sections.eligibility".

These rules check the *shape* of the data only. They never decide whether a fact is true:
the owner verifies every fact against the official source before writing it.
"""

from datetime import date
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    field_validator,
    model_validator,
)

DEFAULT_DOMAIN_ALLOWLIST = ("gov.in", "nic.in")

# A string that must contain something other than spaces.
NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class StrictModel(BaseModel):
    # Reject unknown keys, so a typo such as "eligiblity" is an error instead of silently ignored.
    model_config = ConfigDict(extra="forbid")


class Name(StrictModel):
    en: NonEmpty
    hi: NonEmpty | None = None


class Target(StrictModel):
    """Coarse hints, used only to filter out schemes someone is clearly not eligible for."""

    occupation: list[NonEmpty] = []
    gender: Literal["female", "male", "transgender"] | None = None
    min_age: Annotated[int, Field(ge=0, le=120)] | None = None
    max_age: Annotated[int, Field(ge=0, le=120)] | None = None

    @model_validator(mode="after")
    def ages_in_order(self) -> "Target":
        if self.min_age is not None and self.max_age is not None and self.min_age > self.max_age:
            raise ValueError("min_age must not be greater than max_age")
        return self


class Sections(StrictModel):
    """The text the bot answers from. Each section becomes one searchable chunk later."""

    overview: NonEmpty | None = None
    eligibility: NonEmpty
    exclusions: NonEmpty | None = None
    benefits: NonEmpty
    documents: NonEmpty | None = None
    how_to_apply: NonEmpty


class Faq(StrictModel):
    q: NonEmpty
    a: NonEmpty


class Source(StrictModel):
    url: NonEmpty
    title: NonEmpty
    accessed: date
    # Escape hatch for a genuine official source outside gov.in/nic.in. Use rarely.
    allow_non_gov: bool = False

    @model_validator(mode="after")
    def official_https_url(self, info: ValidationInfo) -> "Source":
        parts = urlsplit(self.url)
        if parts.scheme != "https":
            raise ValueError(f"url must start with https:// (got '{parts.scheme or 'no scheme'}')")
        host = (parts.hostname or "").lower()
        if not host:
            raise ValueError("url has no domain")
        if self.allow_non_gov:
            return self
        allowlist = (info.context or {}).get("domain_allowlist", DEFAULT_DOMAIN_ALLOWLIST)
        # Exact match or a real subdomain: "pmkisan.gov.in" passes, "fakegov.in" does not.
        if not any(host == domain or host.endswith("." + domain) for domain in allowlist):
            raise ValueError(
                f"url domain '{host}' is not an official domain ({', '.join(allowlist)}); "
                "set allow_non_gov: true only if this really is the official source"
            )
        return self


class Enrolment(StrictModel):
    """A warning that new applications may not be accepted right now.

    Only for schemes where an official page says, or suggests, that enrolment is closed.
    There is deliberately no "open" value: the data never promises that applications are accepted.
    Leave the whole block out when nothing like that is known.
    """

    status: Literal["closed", "uncertain"]
    # The exact official sentence this status rests on, so the status is never a guess.
    evidence: NonEmpty
    # Must be one of the scheme's sources (checked in Scheme below).
    source_url: NonEmpty
    # When you last checked the enrolment status; it changes faster than eligibility rules.
    checked: date


class Scheme(StrictModel):
    id: Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]
    name: Name
    aliases: list[NonEmpty] = []
    level: Literal["central", "state"]
    state_code: Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")] | None = None
    ministry: NonEmpty | None = None
    categories: Annotated[list[NonEmpty], Field(min_length=1)]
    target: Target = Target()
    sections: Sections
    faq: list[Faq] = []
    sources: Annotated[list[Source], Field(min_length=1)]
    enrolment: Enrolment | None = None
    last_verified: date

    @field_validator("id", mode="before")
    @classmethod
    def explain_id_rule(cls, value: object) -> object:
        if isinstance(value, str) and value and not value.islower():
            raise ValueError("id must be lowercase words joined by hyphens, e.g. 'pm-kisan'")
        return value

    @model_validator(mode="after")
    def state_code_matches_level(self) -> "Scheme":
        if self.level == "state" and self.state_code is None:
            raise ValueError("state schemes need a state_code, e.g. 'MP'")
        if self.level == "central" and self.state_code is not None:
            raise ValueError("central schemes must have state_code: null")
        return self

    @model_validator(mode="after")
    def enrolment_source_is_listed(self) -> "Scheme":
        # The evidence must come from a page that is already cited and checked like the others.
        if self.enrolment is not None and self.enrolment.source_url not in {s.url for s in self.sources}:
            raise ValueError("enrolment.source_url must be one of the urls in sources")
        return self

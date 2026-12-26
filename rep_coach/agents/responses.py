"""The shape of every answer the agents give. The AI reads the names and descriptions below."""

from pydantic import BaseModel, Field

THEY = ' Say "the seller", not a name, and "they", never he or she.'


class Problem(BaseModel):
    skill: str = Field(description="Exact skill name from rules.skills.")
    evidence: list[str] = Field(description="1-3 evidence_id values that get_skill_lines returned for it.")
    habit: str = Field(description="One sentence: the habit on calls that keeps this skill low." + THEY)
    watch: str = Field(description="The scorecard line that will show whether the habit changes.")
    next_move: str = Field(description="One small thing to do differently on the next call." + THEY)


class Order(BaseModel):
    """What the course picker must find."""

    skills: list[str] = Field(description="Skills from rules.skills to teach, in the same order.")
    why: str = Field(description="What the lessons should train, in 1-3 sentences.")


class Plan(BaseModel):
    """This week's plan for the seller."""

    goal: str = Field(
        description="What this seller will do well when coaching has worked. Stays the same." + THEY
    )
    what_changed: str = Field(description="What is moving on calls and in scores, and what is not." + THEY)
    problems: list[Problem] = Field(description="Up to 3, most important first. Empty when nothing is weak.")
    order: Order
    manager_watch: str = Field(
        description="One habit the manager should listen for this week. Only the habit itself." + THEY
    )
    manager_ask: str = Field(
        description="One open question from the manager to the seller. Only the question itself." + THEY
    )
    check_next_week: str = Field(description="What to look at first next week." + THEY)


class Reply(BaseModel):
    """Your reply when the course picker could not fill the order."""

    accept_offer: bool = Field(description="True to give the seller the closest lessons it offered.")
    order: Order = Field(description="A changed order when you do not accept. Else the same order again.")
    reason: str = Field(description="One sentence.")


class Pick(BaseModel):
    lesson_id: str = Field(description="An id that search_lessons returned.")
    reason: str = Field(description="One short sentence: why this lesson, for this seller." + THEY)


class PickerAnswer(BaseModel):
    """The answer to the coach's order."""

    found: bool = Field(description="True only when the picks match the order exactly.")
    picks: list[Pick] = Field(description="The lessons. When found is false, the closest you can offer.")
    missing: str = Field(description="What the catalog does not have. Empty when found is true.")

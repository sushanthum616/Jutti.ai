"""load_skill: hands the model a skill's steps when a request matches it."""

import logging
import re
from enum import Enum

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from ..skills import shipped_skills
from .backend import invalid_request, unavailable

logger = logging.getLogger(__name__)


def _normalize(name: str | None) -> str:
    """"Review Watch", "review_watch" and "review-watch" all name the same skill."""
    return re.sub(r"[\s_]+", "-", (name or "").strip().casefold())


def get_skill_instructions(name: str | None) -> dict:
    try:
        skills = shipped_skills()
    except (OSError, ValueError) as exc:
        logger.warning("Skills could not be loaded (%s)", type(exc).__name__)
        return unavailable("Skills", "the skill files could not be read")
    skill = skills.get(_normalize(name))
    if skill is None:
        return invalid_request(
            f"Unknown skill. Available skills: {', '.join(sorted(skills))}. "
            "For questions about restaurant policies or procedures, call "
            "search_restaurant_docs instead."
        )
    return {"skill": skill.name, "description": skill.description, "instructions": skill.instructions}


# The schema lists the real skill names as an enum, so the model sees the only
# valid choices instead of inventing one ("overtime") for an unrelated request.
# An Enum class, because LangChain keeps it in the tool schema (a Literal with one
# value becomes "const", and extra Field schema is dropped).
SkillName = Enum("SkillName", {name.replace("-", "_"): name for name in sorted(shipped_skills())}, type=str)


class LoadSkillInput(BaseModel):
    name: SkillName = Field(description='The skill\'s name exactly as listed, such as "review-watch".')


@tool(args_schema=LoadSkillInput)
def load_skill(name: SkillName | str) -> dict:
    """Load the step-by-step instructions for one of the skills listed in your instructions, then follow them."""
    return get_skill_instructions(name.value if isinstance(name, Enum) else name)

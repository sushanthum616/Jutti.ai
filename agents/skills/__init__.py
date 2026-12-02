"""Skills: step-by-step playbooks the agent loads only when a request needs one.

Each skill is a folder with a SKILL.md file:

    ---
    name: review-watch
    description: One line the model sees in every prompt.
    tools: get_reviews
    ---
    1. Numbered steps, naming the exact tools to call.

Only the name and description go into the system prompt (the skill index). The
steps are fetched with the load_skill tool when a request matches, so the prompt
stays short no matter how many skills exist ("progressive disclosure").
The optional `tools` line names tools the model only sees after loading the
skill, so the skill's steps can't be skipped and each decision has fewer tools.
The optional `model` line is `local` (default) or `cloud`: once a `cloud` skill
is loaded, the rest of that question runs on the cloud model when one is
configured (agents/llm/failover.py). The skill eval decides which skills need it.
Malformed skill files raise at load time instead of half-working.
"""

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

SKILLS_DIR = Path(__file__).resolve().parent
SKILL_FILE = "SKILL.md"
# The description sits in every prompt; keep it to one short line.
MAX_DESCRIPTION_CHARS = 200
FENCE = "---"
SKILL_MODELS = ("local", "cloud")
# AGENT_SKILLS=off removes the skill index from the prompt. Small models cannot follow
# skills (qwen2.5:3b scored 0/12) and the index pulled their policy questions away from
# search_restaurant_docs, so local 3B runs turn it off. The tool list is unchanged.
SKILLS_SETTING = "AGENT_SKILLS"
_ON = frozenset({"on", "true", "1"})
_OFF = frozenset({"off", "false", "0"})


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    instructions: str
    # Tools that become available only after this skill is loaded.
    tools: tuple[str, ...] = ()
    # "cloud": the steps after loading run on the cloud model (if configured).
    model: str = "local"


def _parse(folder: str, text: str) -> Skill:
    lines = text.strip().splitlines()
    if not lines or lines[0].strip() != FENCE or FENCE not in (line.strip() for line in lines[1:]):
        raise ValueError(f"{folder}/{SKILL_FILE}: must start with a '---' front-matter block")
    end = next(i for i, line in enumerate(lines[1:], start=1) if line.strip() == FENCE)
    fields = dict(
        (key.strip(), value.strip())
        for key, sep, value in (line.partition(":") for line in lines[1:end])
        if sep
    )
    name, description = fields.get("name", ""), fields.get("description", "")
    instructions = "\n".join(lines[end + 1 :]).strip()
    if name != folder:
        raise ValueError(f"{folder}/{SKILL_FILE}: name must match its folder ({folder!r})")
    if not description or len(description) > MAX_DESCRIPTION_CHARS:
        raise ValueError(f"{folder}/{SKILL_FILE}: description must be 1 to {MAX_DESCRIPTION_CHARS} characters")
    if not instructions:
        raise ValueError(f"{folder}/{SKILL_FILE}: has no steps")
    tools = tuple(t.strip() for t in fields.get("tools", "").split(",") if t.strip())
    model = fields.get("model", "local").casefold()
    if model not in SKILL_MODELS:
        raise ValueError(f"{folder}/{SKILL_FILE}: model must be one of {', '.join(SKILL_MODELS)}")
    return Skill(name=name, description=description, instructions=instructions, tools=tools, model=model)


def load_skills(directory: Path = SKILLS_DIR) -> dict[str, Skill]:
    """Every <folder>/SKILL.md under `directory`, by name."""
    skills = {}
    for path in sorted(directory.glob(f"*/{SKILL_FILE}")):
        skill = _parse(path.parent.name, path.read_text(encoding="utf-8"))
        skills[skill.name] = skill
    return skills


def skills_enabled() -> bool:
    """Whether the model is offered skills. Read on every call; defaults to on."""
    raw = os.environ.get(SKILLS_SETTING, "on").strip().casefold()
    if raw in _ON:
        return True
    if raw in _OFF:
        return False
    raise ValueError(f"{SKILLS_SETTING} must be on or off")


@lru_cache(maxsize=1)
def shipped_skills() -> dict[str, Skill]:
    """The skills in this package, read once per process."""
    return load_skills(SKILLS_DIR)


def skill_index(skills: dict[str, Skill]) -> str:
    """One line per skill for the system prompt: "- name: description"."""
    return "\n".join(f"- {skill.name}: {skill.description}" for _, skill in sorted(skills.items()))

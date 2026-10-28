"""No skill body holds a `$` followed by a digit (`skills/*/SKILL.md`).

The runtime substitutes `$0`, `$1`, ... in a skill's body with the arguments the skill was invoked
with, before the agent reads it. A body that says a session "costs about $0.15" then reaches the
agent as "costs about <the arguments>.15": the sentence is wrong, and nothing shows it. Write an
amount as "0.15 USD" or "15 cents" instead.

The frontmatter is not substituted, but it is checked too: a description is the first thing copied
into a body.
"""
from __future__ import annotations

import re
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
SKILLS = sorted((PACKAGE / "skills").glob("*/SKILL.md"))
DOLLAR_DIGIT = re.compile(r"\$[0-9]")


def offending_lines(text: str) -> list[str]:
    return [f"{n}: {line.strip()}" for n, line in enumerate(text.split("\n"), 1) if DOLLAR_DIGIT.search(line)]


def test_there_are_skills_to_check():
    assert SKILLS, "no skills/*/SKILL.md found"


def test_no_skill_holds_a_dollar_followed_by_a_digit():
    found = {}
    for path in SKILLS:
        lines = offending_lines(path.read_text(encoding="utf-8"))
        if lines:
            found[path.parent.name] = lines
    assert not found, found


def test_the_check_catches_an_amount_and_leaves_a_variable_alone():
    assert offending_lines("A session costs about $0.15 before it starts.")
    assert offending_lines("run it with $1 as the screen")
    assert not offending_lines('python "${CLAUDE_PLUGIN_ROOT}/scripts/ak.py" --ak "$AK_RUN_DIR"')
    assert not offending_lines("A session costs about 0.15 USD before it starts.")

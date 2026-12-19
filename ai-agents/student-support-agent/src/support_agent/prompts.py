"""Load versioned prompt templates from the prompts/ directory.

Each prompt file starts with a small front-matter block:

    ---
    version: system-v1
    description: ...
    ---
    Prompt text with {{placeholders}}.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_PLACEHOLDER = re.compile(r"\{\{\s*(\w+)\s*\}\}")


@dataclass(frozen=True)
class Prompt:
    name: str
    version: str
    template: str

    def render(self, **values: object) -> str:
        def substitute(match: re.Match[str]) -> str:
            key = match.group(1)
            if key not in values:
                raise KeyError(f"Prompt {self.name!r} needs a value for {key!r}")
            return str(values[key])

        return _PLACEHOLDER.sub(substitute, self.template)


class PromptLibrary:
    def __init__(self, prompts_dir: Path) -> None:
        self.prompts_dir = prompts_dir

    def load(self, name: str) -> Prompt:
        path = self.prompts_dir / f"{name}.md"
        text = path.read_text(encoding="utf-8")
        meta, body = _split_front_matter(text)
        if "version" not in meta:
            raise ValueError(f"{path} has no 'version' in its front matter")
        return Prompt(name=name, version=meta["version"], template=body.strip() + "\n")


def _split_front_matter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---"):
        return {}, text
    _, header, body = text.split("---", 2)
    meta: dict[str, str] = {}
    for line in header.strip().splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            meta[key.strip()] = value.strip()
    return meta, body

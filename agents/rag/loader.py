"""Restaurant policy documents, split into citable sections.

Each document is markdown: one "# Title" line, an optional "> ..." banner,
then "## Heading" sections. One section is one chunk: it covers one topic,
so its embedding stays focused and its citation ("Staff Handbook › Overtime")
points at exactly what the answer used. Malformed documents raise instead of
being indexed half-right.
"""

import re
from dataclasses import dataclass
from pathlib import Path

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"
# A section longer than this probably covers more than one topic; split it.
MAX_SECTION_CHARS = 1200


@dataclass(frozen=True)
class Section:
    source: str
    doc_title: str
    heading: str
    text: str

    @property
    def id(self) -> str:
        slug = re.sub(r"[^a-z0-9]+", "-", self.heading.casefold()).strip("-")
        return f"{Path(self.source).stem}#{slug}"

    @property
    def citation(self) -> str:
        return f"{self.doc_title} › {self.heading}"

    @property
    def embedding_text(self) -> str:
        # The title and heading give a short section the context it lacks on its own.
        return f"{self.doc_title} — {self.heading}\n{self.text}"


def _title(lines: list[str], source: str) -> str:
    for line in lines:
        if line.startswith("# "):
            return line[2:].strip()
        if line.strip():
            break
    raise ValueError(f"{source}: the first line must be a '# ' title")


def parse_document(text: str, source: str) -> list[Section]:
    lines = text.splitlines()
    title = _title(lines, source)
    sections: list[Section] = []
    heading: str | None = None
    body: list[str] = []

    def close() -> None:
        if heading is None:
            return
        content = "\n".join(body).strip()
        if not content:
            raise ValueError(f"{source}: section '{heading}' is empty")
        sections.append(Section(source, title, heading, content))

    for line in lines[lines.index(f"# {title}") + 1:]:
        if line.startswith("## "):
            close()
            heading, body = line[3:].strip(), []
        elif heading is not None:
            body.append(line)
        elif line.strip() and not line.startswith(">"):
            raise ValueError(f"{source}: text before the first section: {line.strip()[:40]!r}")
    close()

    if not sections:
        raise ValueError(f"{source}: no sections ('## ' headings) found")
    ids = [section.id for section in sections]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{source}: duplicate section headings")
    return sections


def load_knowledge(folder: Path = KNOWLEDGE_DIR) -> list[Section]:
    """Every section of every markdown document in the folder, in file-name order."""
    return [
        section
        for path in sorted(folder.glob("*.md"))
        for section in parse_document(path.read_text(encoding="utf-8"), path.name)
    ]

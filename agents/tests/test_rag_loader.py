from pathlib import Path

import pytest

from agents.rag.loader import KNOWLEDGE_DIR, MAX_SECTION_CHARS, Section, load_knowledge, parse_document

DOC = """# Staff Handbook

> Sample policy written for the RestroPilot capstone demo.

## Overtime

Overtime is paid at 1.5 times
the regular rate.

## Breaks and meals

One 30-minute meal break.
"""


def test_each_second_level_heading_becomes_one_section():
    sections = parse_document(DOC, "staff-handbook.md")

    assert sections == [
        Section("staff-handbook.md", "Staff Handbook", "Overtime",
                "Overtime is paid at 1.5 times\nthe regular rate."),
        Section("staff-handbook.md", "Staff Handbook", "Breaks and meals", "One 30-minute meal break."),
    ]


def test_section_ids_and_citations_name_the_document_and_heading():
    overtime = parse_document(DOC, "staff-handbook.md")[0]

    assert overtime.id == "staff-handbook#overtime"
    assert overtime.citation == "Staff Handbook › Overtime"


def test_embedded_text_carries_the_document_and_heading_for_context():
    overtime = parse_document(DOC, "staff-handbook.md")[0]

    assert overtime.embedding_text == (
        "Staff Handbook — Overtime\nOvertime is paid at 1.5 times\nthe regular rate."
    )


@pytest.mark.parametrize(
    "text, problem",
    [
        ("## Overtime\n\nText.", "title"),  # no "# Title" line
        ("# Handbook\n\nStray intro text.\n\n## Overtime\n\nText.", "before the first section"),
        ("# Handbook\n\n## Overtime\n\n## Breaks\n\nText.", "empty"),
        ("# Handbook\n\n> Only a banner.", "no sections"),
        ("# Handbook\n\n## Overtime\n\nA.\n\n## Overtime\n\nB.", "duplicate"),
    ],
)
def test_malformed_documents_fail_loudly(text, problem):
    with pytest.raises(ValueError, match=problem):
        parse_document(text, "bad.md")


def test_loads_every_markdown_file_in_a_folder_in_name_order(tmp_path: Path):
    (tmp_path / "b-doc.md").write_text("# B\n\n## One\n\nText b.")
    (tmp_path / "a-doc.md").write_text("# A\n\n## One\n\nText a.")
    (tmp_path / "notes.txt").write_text("ignored")

    assert [s.id for s in load_knowledge(tmp_path)] == ["a-doc#one", "b-doc#one"]


def test_the_real_knowledge_base_is_well_formed():
    sections = load_knowledge(KNOWLEDGE_DIR)

    assert len({s.source for s in sections}) >= 5
    assert len({s.id for s in sections}) == len(sections)
    # Small sections keep each embedding about one topic and each citation precise.
    assert all(len(s.text) <= MAX_SECTION_CHARS for s in sections)

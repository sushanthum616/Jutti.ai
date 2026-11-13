import pytest

from agents.rag.keyword_index import KeywordIndex, tokenize
from agents.rag.loader import KNOWLEDGE_DIR, Section, load_knowledge

SECTIONS = [
    Section("staff-handbook.md", "Staff Handbook", "Overtime",
            "Overtime is any time worked over 8 hours. It is paid at 1.5 times the hourly rate."),
    Section("staff-handbook.md", "Staff Handbook", "Breaks and meals",
            "Staff working more than 5 hours get one unpaid 30-minute meal break."),
    Section("opening-and-closing.md", "Opening and Closing Procedures", "Closing checklist",
            "Closing starts after the last guest is seated. Clean and sanitize every prep surface."),
]


def test_tokenize_lowercases_drops_filler_words_and_folds_word_forms():
    assert tokenize("What is our CLOSING policy?") == ["clos"]
    assert tokenize("closes") == tokenize("close") == tokenize("closing")
    assert tokenize("breaks") == tokenize("break")


def test_the_section_sharing_the_rare_words_ranks_first():
    hits = KeywordIndex(SECTIONS).search("How is overtime paid?", k=3)

    assert hits[0].section.heading == "Overtime"
    assert hits[0].score > 0.9


def test_score_is_how_much_of_the_question_the_section_covers():
    index = KeywordIndex(SECTIONS)

    assert index.search("weather tomorrow", k=3) == []  # no shared words: nothing returned
    partial = index.search("overtime parking", k=1)[0]
    assert partial.section.heading == "Overtime"
    assert 0 < partial.score < 1


def test_returns_at_most_k_hits_with_scores_between_zero_and_one():
    hits = KeywordIndex(SECTIONS).search("staff hours break closing overtime", k=2)

    assert len(hits) == 2
    assert all(0 < hit.score <= 1 for hit in hits)


@pytest.mark.parametrize(
    "question, heading",
    [
        ("What is our overtime policy?", "Overtime"),
        ("How long is the meal break?", "Breaks and meals"),
        ("What do we do when closing at night?", "Closing checklist"),
        ("How do I report an allergy to the kitchen?", "Allergen handling"),
        ("How do we log thrown away food?", "Logging waste"),
        ("Who can approve a refund?", "Refunds, voids and comps"),
    ],
)
def test_real_knowledge_base_answers_common_questions(question, heading):
    hits = KeywordIndex(load_knowledge(KNOWLEDGE_DIR)).search(question, k=3)

    assert heading in [hit.section.heading for hit in hits]

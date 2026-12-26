import json

from rep_coach.helpers import text
from rep_coach.helpers.files import save_json
from rep_coach.steps.label_skills import label_lessons, label_text

NAMES = ["Demo", "Negotiation", "Active Listening", "Competitive positioning"]


def fake_ask(answers):
    calls = []

    def ask(system, user, model):
        calls.append(user)
        return model.model_validate(answers[(len(calls) - 1) % len(answers)])

    ask.calls = calls
    return ask


def test_phrase_from_each_template():
    assert text.phrase_of("<p>This asset covers holding price.</p>") == "holding price"
    assert text.phrase_of("A guided path on holding price. About 40 minutes.") == "holding price"
    assert text.phrase_of("Practise a buyer. You will be scored on holding price.") == "holding price"
    assert text.phrase_of("Shoutout to the team") is None


def test_exact_match_whole_word_any_case():
    assert text.exact_match("Quick tip on Competitive Positioning", NAMES) == ["Competitive positioning"]
    assert text.exact_match("running a tailored demo", NAMES) == ["Demo"]
    assert text.exact_match("demonstration day", NAMES) == []


def test_named_skill_needs_no_ai_and_each_text_is_labelled_once(tmp_path):
    ask = fake_ask([{"main": "Negotiation", "second": "none"}])
    assert label_text("Demo tips", "Lesson", NAMES, ask) == ["Demo"] and ask.calls == []
    items = [{"id": i, "title": i, "description": "This covers holding price."} for i in ("L1", "L2")]
    week = tmp_path / "week_0"
    save_json(week / "list_learning_content.json", items)
    save_json(week / "archived_content.json", [])
    for _ in range(2):
        found = label_lessons(week, NAMES, ask)
    assert found == {"L1": "Negotiation", "L2": "Negotiation"} and len(ask.calls) == 1


def test_unanimous_vote_and_none():
    ask = fake_ask([{"main": "Negotiation", "second": "Demo"}])
    assert label_text("holding price", "Lesson", NAMES, ask, 5) == ["Negotiation", "Demo"]
    ask = fake_ask([{"main": "none", "second": "none"}])
    assert label_text("Shoutout to the team", "Lesson", NAMES, ask) == []


def test_a_scorecard_line_that_names_a_skill_is_still_asked_about():
    ask = fake_ask([{"main": "Negotiation", "second": "none"}])
    assert label_text("Holds price in the demo", "Criterion", NAMES, ask, 5) == ["Negotiation"]


def test_no_majority_means_no_skill():
    def label(*skills):
        ask = fake_ask([{"main": skill, "second": "none"} for skill in skills])
        return label_text("Asks for the business", "Criterion", NAMES, ask, 5)

    assert label("Demo", "Demo", "Demo", "Negotiation", "Negotiation") == ["Demo"]
    assert label("Demo", "Demo", "Negotiation", "Negotiation", "none") == []


def test_criterion_parts():
    assert text.criterion_parts("2. Goals and challenges (weight x2)") == ("Goals and challenges", 2)
    assert text.criterion_parts("Active listening") == ("Active listening", 1)


def test_prompt_lists_skills_and_wraps_text():
    ask = fake_ask([{"main": "Demo", "second": "none"}])
    label_text("show the product", "Lesson", NAMES, ask)
    assert json.dumps(NAMES) in ask.calls[0] and "<text>show the product</text>" in ask.calls[0]

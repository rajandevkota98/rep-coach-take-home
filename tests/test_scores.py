from rep_coach.week_data import scores

CRITERIA = {
    "Asks questions": {"skills": ["Questions"]},
    "Discovery & Questioning": {"skills": ["Discovery", "Questions"]},
}


def card(cid, user, title, criterion, score, reviewer=None, call=None):
    return {
        "id": cid,
        "reviewed_user": {"id": user},
        "reviewer_user": {"id": reviewer} if reviewer else None,
        "scorecard_title": title,
        "url": call or f"call-{cid}",
        "call_started": "2026-11-01",
        "evaluation": {"evaluations": [{"criterion": criterion, "score": score, "max_score": 5}]},
    }


def test_a_line_with_two_skills_counts_fully_for_both():
    obs = scores.card_observations([card("e1", "hugo", "General", "Discovery & Questioning", 1)], CRITERIA)
    assert [(o["skill"], o["value"]) for o in obs] == [("Discovery", 0.2), ("Questions", 0.2)]


def test_a_line_with_no_skill_is_ignored():
    assert scores.card_observations([card("e1", "hugo", "General", "Mystery", 0)], CRITERIA) == []


def test_a_line_without_a_mark_is_ignored():
    assert scores.card_observations([card("e1", "hugo", "General", "Asks questions", None)], CRITERIA) == []


def test_a_score_is_the_plain_average_whoever_reviewed_it():
    cards = [card("a", "hugo", "Old", "Asks questions", 1, reviewer="strict")]
    cards += [card("b", "hugo", "New", "Asks questions", 4), card("c", "ana", "New", "Asks questions", 5)]
    skills = scores.score_sellers(scores.card_observations(cards, CRITERIA))
    assert skills["hugo"]["Questions"]["score"] == 0.5


def obs_row(user, skill, value, eid, call, started="2026-11-01"):
    return {
        "user_id": user,
        "started": started,
        "skill": skill,
        "value": value,
        "evidence_id": eid,
        "call": call,
    }


def test_evidence_is_own_and_confidence_counts_calls():
    obs = [obs_row("hugo", "Demo", 0.2, f"h{i}", f"c{i}") for i in range(3)]
    obs += [obs_row("hugo", "Negotiation", 0.0, "h9", "c0"), obs_row("ana", "Demo", 0.9, "a1", "c5")]
    skills = scores.score_sellers(obs)
    assert skills["hugo"]["Demo"]["confidence"] == "high" and set(skills["hugo"]["Demo"]["evidence"]) <= {
        "h0",
        "h1",
        "h2",
    }
    assert skills["hugo"]["Negotiation"]["confidence"] == "low"


def test_evidence_ties_pick_newest_call_not_id():
    obs = [
        obs_row("hugo", "Demo", 0.2, "zzz", "c1", "2026-11-20"),
        obs_row("hugo", "Demo", 0.2, "aaa", "c2", "2026-11-01"),
    ]
    assert scores.score_sellers(obs)["hugo"]["Demo"]["evidence"] == ["zzz", "aaa"]

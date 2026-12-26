"""The company's weight for each skill, from the names of its scorecard lines."""

from rep_coach.week_data import company


def test_only_the_main_skill_gets_the_lines_weight(monkeypatch):
    lines = {
        "Business impact (weight x3)": {"weight": 3, "skills": ["Pain", "Presence"]},
        "Exec composure (weight x1)": {"weight": 1, "skills": ["Presence"]},
        "Aligns the buyer (weight x2)": {"weight": 2, "skills": ["Stakeholders", "Champions"]},
    }
    monkeypatch.setattr(company, "saved_criteria", lambda data_folder: lines)
    assert company.skill_weights(None) == {"Pain": 3, "Presence": 1, "Stakeholders": 2, "Champions": 2}


def test_new_sellers_start_with_what_the_company_weighs_most_and_is_weakest_at():
    def view(weight, average):
        return {"card_weight": weight, "manager_assigned": 0, "company_avg_5": average}

    views = {"A": view(1, 1.0), "B": view(3, 2.5), "C": view(3, 2.0), "D": view(2, 3.0), "E": view(3, None)}
    assert company.starter_skills(views) == ["C", "B", "D"]

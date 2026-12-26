"""What the company cares about: its skills, their weights, what managers assign, and average scores."""

from collections import Counter, defaultdict

from rep_coach.constant import SKILLS_AT_ONCE, SKILLS_FILE, TASKS_FILE
from rep_coach.helpers.files import read_saved
from rep_coach.helpers.text import phrase_of
from rep_coach.week_data.scores import averages, saved_criteria


def skill_table(data_folder):
    """Skill name -> skill id, in the server's order."""
    groups = read_saved(data_folder, SKILLS_FILE)["results"]
    return {skill["name"]: skill["id"] for group in groups for skill in group["skills"]}


def skill_weights(data_folder):
    """Skill -> the highest weight of the scorecard lines that are mainly about it.

    The company writes the weight in the line's name: "Asks for the business (weight x2)". A skill that is
    never a line's main skill takes the highest weight of the lines where it comes second.
    """
    main, second = defaultdict(int), defaultdict(int)
    for criterion in saved_criteria(data_folder).values():
        for place, skill in enumerate(criterion["skills"]):
            weights = second if place else main
            weights[skill] = max(weights[skill], criterion["weight"])
    return dict(second) | dict(main)


def skill_links(data_folder):
    """Skill -> the skills that share a scorecard line with it. Teaching one half-helps the others."""
    links = defaultdict(set)
    for criterion in saved_criteria(data_folder).values():
        for skill in criterion["skills"]:
            links[skill].update(other for other in criterion["skills"] if other != skill)
    return links


def skill_lessons(week_data):
    """Skill -> what its lessons teach, in the catalog's words."""
    taught = {lesson["skill"]: phrase_of(lesson["about"]) for lesson in week_data["catalog"]}
    return {skill: taught.get(skill) or skill for skill in week_data["skills"]}


def company_priorities(data_folder, observations, labels, me):
    """What the company cares about, per skill.

    Args:
        data_folder: The saved week.
        observations: Every sales call mark of that week.
        labels: lesson id -> skill.
        me: The coach's own user ID. Its own assignments don't count as the managers'.

    Returns:
        skill -> {"card_weight", "manager_assigned", "managers", "company_avg_5"}. The average is out of 5.
    """
    weights = skill_weights(data_folder)
    average = averages(observations, "skill")
    assigned, managers = Counter(), defaultdict(set)
    for task in read_saved(data_folder, TASKS_FILE):
        skill = labels.get(task["learning_content"]["id"])
        if skill and task["added_by"] != me:
            assigned[skill] += 1
            managers[skill].add(task["added_by"])
    return {
        skill: {
            "card_weight": weights.get(skill, 1),
            "manager_assigned": assigned[skill],
            "managers": len(managers[skill]),
            "company_avg_5": round(average[skill] * 5, 2) if skill in average else None,
        }
        for skill in skill_table(data_folder)
    }


def starter_skills(company):
    """For sellers with no scores: the 3 skills the company weighs most, assigns most and is weakest at."""
    scored = [skill for skill, view in company.items() if view["company_avg_5"] is not None]

    def need(skill):
        view = company[skill]
        return -view["card_weight"], -view["manager_assigned"], view["company_avg_5"]

    return sorted(scored, key=need)[:SKILLS_AT_ONCE]

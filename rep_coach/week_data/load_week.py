"""One saved week, ready to use: everything all sellers share."""

from collections import defaultdict
from datetime import datetime

from rep_coach.constant import LESSON_LABELS_FILE, STATUS_FILE, USERS_FILE, WHOAMI_FILE
from rep_coach.helpers.errors import RepCoachError
from rep_coach.helpers.files import read_saved
from rep_coach.week_data.company import company_priorities, skill_links, skill_table, starter_skills
from rep_coach.week_data.lessons import all_content, lesson_catalog
from rep_coach.week_data.results import our_lessons, track_record
from rep_coach.week_data.scores import score_sellers, week_observations


def saved_lesson_skills(data_folder):
    """Lesson id -> its main skill, or None."""
    return read_saved(data_folder.parent, LESSON_LABELS_FILE)["items"]


def group_by_seller(observations):
    """User id -> that seller's observations."""
    by_seller = defaultdict(list)
    for observation in observations:
        by_seller[observation["user_id"]].append(observation)
    return by_seller


def load_week(data_folder):
    """Turn one week's saved files into the data every later step shares.

    Args:
        data_folder: The saved week, such as artifacts/<run>/cache/week_0.

    Returns:
        A dict with the users, skills, scores, observations, lessons, company priorities and
        how our earlier lessons turned out.
    """
    status = read_saved(data_folder, STATUS_FILE)
    me = read_saved(data_folder, WHOAMI_FILE)["id"]
    users = read_saved(data_folder, USERS_FILE)

    labels = saved_lesson_skills(data_folder)
    observations = week_observations(data_folder)
    scores = score_sellers(observations)
    company = company_priorities(data_folder, observations, labels, me)
    lessons = lesson_catalog(data_folder, labels)

    week_data = {
        "data_folder": data_folder,
        "me": me,
        "week": status["current_week"],
        "now": datetime.fromisoformat(status["now"]),
        "week_cap": status["max_new_assignments_per_user_per_week"],
        "users": {user["id"]: user for user in users},
        "skills": skill_table(data_folder),
        "scores": scores,
        "obs": group_by_seller(observations),
        "all_obs": observations,
        "labels": labels,
        "catalog": lessons,
        "content": all_content(data_folder),
        "company": company,
        "links": skill_links(data_folder),
        "starters": starter_skills(company),
    }
    week_data["our_lessons"] = our_lessons(week_data)
    week_data["track_record"] = track_record(week_data)
    return week_data


def name_of(week_data, user_id):
    """A user's full name, or None when we don't know them."""
    return week_data["users"].get(user_id, {}).get("full_name")


def sellers_by_name(week_data, only=None):
    """The sellers, sorted by name.

    Args:
        week_data: The shared data from load_week.
        only: Keep only the sellers with these full names. An unknown name stops the run.
    """
    sellers = [user for user in week_data["users"].values() if user["access_role"] == "standard"]
    if only:
        unknown = set(only) - {user["full_name"] for user in sellers}
        if unknown:
            raise RepCoachError(f"no seller is called {', '.join(sorted(unknown))}")
        sellers = [user for user in sellers if user["full_name"] in only]
    return sorted(sellers, key=lambda user: user["full_name"])

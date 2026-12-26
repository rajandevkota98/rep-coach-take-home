"""The guard: checks everything both agents decide, and the whole week once more before it is sent.

The checks on the agents return what they kept and a list of drops: one sentence per thing refused."""

from rep_coach.constant import MOMENTS_PER_SKILL
from rep_coach.helpers.errors import RepCoachError
from rep_coach.helpers.logs import log
from rep_coach.seller.build_profile import build_profile
from rep_coach.seller.set_rules import spare_skills
from rep_coach.week_data.lessons import open_lessons, plain_title


def check_problems(problems, profile):
    """Keep problems that are weak skills of this seller and have evidence of their own.

    Args:
        problems: The planner's problems, each with a "skill" and its "evidence".
        profile: The seller, from build_profile.

    Returns:
        (kept problems, drops). Made-up evidence IDs are removed from the kept problems, and the newest
        bad moments from the seller's calls are added.
    """
    weak_skills = [weak["skill"] for weak in profile["weak_skills"]]
    kept, drops = [], []
    for problem in problems:
        skill = problem["skill"]
        own_evidence = [item for item in problem["evidence"] if item in profile["evidence"].get(skill, ())]
        if skill not in weak_skills:
            drops.append(f"problem {skill!r}: not on the focus list")
        elif not own_evidence:
            drops.append(f"problem {skill!r}: no evidence of this seller for this skill")
        elif skill in [kept_problem["skill"] for kept_problem in kept]:
            drops.append(f"problem {skill!r}: repeated")
        else:
            moments = profile["moments"].get(skill, [])[:MOMENTS_PER_SKILL]
            kept.append(problem | {"evidence": own_evidence, "moments": moments})
    return kept, drops


def check_order(order, rules):
    """Make the planner's order follow the rules.

    Args:
        order: {"skills", "why"}. The baseline gives no "why".
        rules: The seller's rules, from set_rules.

    Returns:
        (order, drops). With up to 3 skills in the rules, every one of them is in the order.
    """
    allowed = rules["skills"]
    drops = [f"order: {skill!r} is not in the rules" for skill in order["skills"] if skill not in allowed]
    chosen = [skill for skill in allowed if skill in order["skills"]]
    skills = chosen if chosen and len(allowed) > rules["lessons"] else allowed
    return order | {"skills": skills, "lessons": rules["lessons"]}, drops


def check_plan(plan, profile):
    """Check the problems and the order of the planner's plan.

    Args:
        plan: The planner's plan.
        profile: The seller, from build_profile.

    Returns:
        (checked plan, drops).
    """
    problems, problem_drops = check_problems(plan["problems"], profile)
    order, order_drops = check_order(plan["order"], profile["rules"])
    checked = {"focus": profile["rules"]["skills"], "problems": problems, "order": order}
    return plan | checked, problem_drops + order_drops


def check_picks(picks, order, lessons):
    """Keep picks the seller may really get. Every skill in the order gets its own lesson first.

    A second lesson on one skill, or one on a connected skill, only counts when the skills in the order
    can't fill the week.

    Args:
        picks: The picker's choices, each {"lesson_id", "skill", "reason"}.
        order: The checked order.
        lessons: What the picker could choose from, from open_lessons.

    Returns:
        (kept picks with their title and size, filled, drops). Filled is True when the week is full.
    """
    lesson_by_id = {lesson["id"]: lesson for lesson in lessons}
    with_lesson = {lesson["skill"] for lesson in lessons} & set(order["skills"])
    extras_left = max(0, order["lessons"] - len(with_lesson))
    kept, drops, titles, taught = [], [], set(), set()
    for pick in picks:
        lesson = lesson_by_id.get(pick["lesson_id"])
        extra = lesson and (lesson["skill"] not in with_lesson or lesson["skill"] in taught)
        if not lesson:
            problem = "not an open lesson for the skills in the order"
        elif plain_title(lesson["title"]) in titles:
            problem = "repeated"
        elif len(kept) >= order["lessons"]:
            problem = "over the weekly limit"
        elif extra and not extras_left:
            problem = f"on {lesson['skill']}, while each skill in the order needs its own lesson"
        else:
            kept.append(pick | {"title": lesson["title"], "size": lesson["size"]})
            titles.add(plain_title(lesson["title"]))
            taught.add(lesson["skill"])
            extras_left -= bool(extra)
            continue
        drops.append(f"lesson {pick['lesson_id']}: {problem}")
    return kept, len(kept) == order["lessons"], drops


def lesson_problems(lessons, rules, available):
    """What is wrong with one seller's lessons.

    Args:
        lessons: The saved lessons, each with its "lesson_id" and "title".
        rules: The seller's rules, from set_rules.
        available: lesson id -> lesson, for everything this seller may still get on their skills.
    """
    ids = [lesson["lesson_id"] for lesson in lessons]
    unknown = [lesson["title"] for lesson in lessons if lesson["lesson_id"] not in available]
    problems = [f"{title!r} is not open to this seller" for title in unknown]
    if len(ids) > rules["lessons"]:
        problems.append(f"{len(ids)} lessons, the limit is {rules['lessons']}")
    if len(set(ids)) < len(ids):
        problems.append("the same lesson twice")
    return problems


def seller_problems(week_data, row):
    """Every rule one seller's saved week breaks."""
    profile = build_profile(week_data, row["user_id"])
    if not profile["facts"]["active"]:
        return ["lessons for a seller who left"] if row["lessons"] else []
    rules, focus = profile["rules"], row["plan"]["focus"]
    skills = spare_skills(week_data, row["user_id"], focus)
    available = {lesson["id"]: lesson for lesson in open_lessons(week_data, profile, skills)}
    problems = lesson_problems(row["lessons"], rules, available)
    if rules["seller_type"] == "weak skills":
        workable = profile["workable"]
        problems += [f"{skill} is not a workable weak skill" for skill in focus if skill not in workable]
    if len(row["lessons"]) < rules["lessons"]:
        log.warning("%s gets only %d lessons", row["name"], len(row["lessons"]))
    return problems


def final_check(week_data, rows):
    """Stop the run, before any write, when a seller's week breaks a rule.

    Args:
        week_data: The shared data from load_week.
        rows: user id -> the seller's row, from coach.json.
    """
    broken = [
        f"{row['name']}: {problem}" for row in rows.values() for problem in seller_problems(week_data, row)
    ]
    if broken:
        raise RepCoachError("nothing was sent, the final check failed: " + "; ".join(broken))
    log.info("final check passed for %d sellers", len(rows))

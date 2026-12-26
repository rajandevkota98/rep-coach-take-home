"""The Markdown files people read: one plan and one trace per seller and week."""

import json

from rep_coach.constant import PLAN_NOTES
from rep_coach.seller.history import lesson_record
from rep_coach.week_data.lessons import overdue


def line_if(label, text, end=()):
    """The line as a list, or nothing when there is no text."""
    return [f"{label} {text}", *end] if text else []


def manager_lines(week_data, row):
    """What the seller's manager can do this week, and which lessons are overdue."""
    tasks = lesson_record(week_data, row["user_id"])["tasks"]
    late = [task["learning_content"]["title"] for task in tasks if overdue(task, week_data["now"])]
    return [
        "",
        "## For the manager",
        f"- **Listen for:** {row['plan']['manager_watch']}",
        f"- **Ask:** {row['plan']['manager_ask']}",
        f"- **Overdue lessons:** {', '.join(late) or 'none'}",
    ]


def plan_markdown(week_data, row):
    """One seller's week as bullet points a sales manager can read."""
    plan, catalog = row["plan"], {lesson["id"]: lesson for lesson in week_data["catalog"]}
    lines = [
        f"# {row['name']}, week {week_data['week']}",
        "",
        *line_if("**Note:**", PLAN_NOTES.get(row["planner"]), end=[""]),
        f"**Goal:** {plan['goal']}",
        "",
        *line_if("**What changed:**", plan.get("what_changed"), end=[""]),
        "## Working on",
    ]
    for problem in plan["problems"]:
        lines += [
            f"- **{problem['skill']}**",
            *line_if("  - Habit:", problem["habit"]),
            *[
                f'  - On {moment["date"]}: "{moment["buyer"]}" - "{moment["seller"]}"'
                for moment in problem["moments"][:1]
            ],
            *line_if("  - Watch:", problem.get("watch")),
            *line_if("  - Next move:", problem.get("next_move")),
        ]
    if not plan["problems"]:
        lines.append("- No weak skill with enough scored calls. Lessons follow the company's priorities.")

    lines += ["", "## Lessons this week"]
    missing = row["rounds"][-1]["missing"] if row["rounds"] else ""
    for picked in row["lessons"]:
        lesson = catalog[picked["lesson_id"]]
        details = f"{lesson['type']}, {lesson['minutes']} min, for {picked['skill']}"
        lines.append(f"- **{lesson['title']}** ({details}): {picked['reason']}")

    if missing:
        lines += ["", f"**The course picker could not find everything:** {missing}"]
    lines += manager_lines(week_data, row)
    lines += ["", *line_if("**Check next week:**", plan.get("check_next_week"), end=[""])]
    return "\n".join(lines).replace('\\"', '"')  # the model sometimes escapes its quotes


def as_text(value):
    """A value as readable text: lists and dicts become indented JSON."""
    return value if isinstance(value, str) else json.dumps(value, indent=1, ensure_ascii=False)


def trace_markdown(name, week, steps):
    """Every step of one seller's week: what went in, what each tool answered, and what came out."""
    lines = [f"# Trace: {name}, week {week}"]
    for number, step in enumerate(steps, 1):
        lines += [
            "",
            f"## {number}. {step['step']}",
            "",
            "**Input**",
            "",
            "```",
            as_text(step["input"]),
            "```",
        ]
        for call in step["tools"]:
            lines += ["", f"**Tool: {call['tool']}** {json.dumps(call['input'])}", "", "```"]
            lines += [as_text(call["output"]), "```"]
        lines += ["", "**Output**", "", "```", as_text(step["output"]), "```"]
        lines += ["", f"**Guard:** {'; '.join(step.get('guard', [])) or 'nothing refused'}"]
    return "\n".join(lines) + "\n"

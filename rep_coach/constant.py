"""Settings: secrets come from .env, everything else is fixed here."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# --- Folders and files ---
ROOT_DIR = Path(__file__).resolve().parents[1]
ARTIFACTS_DIR = ROOT_DIR / "artifacts"  # everything a run makes, one folder per run
LOGS_DIR = ROOT_DIR / "logs"  # one log file per command
EVALUATION_DIR = ARTIFACTS_DIR / "evaluation"  # the two runs that true_effect.py compares

NO_COACHING = "_no_coaching"  # ends the folder name of a run without coaching

# Folders inside a run
DATA_FOLDER = "cache"  # what the server sent, the call notes and the labels
RESULTS_FOLDER = "runs"  # what we made, one folder per week
WEEK_PREFIX = "week_"  # week_0, week_1, ...
CALLS_FOLDER = "calls"
PLANS_FOLDER = "plans"
TRACES_FOLDER = "traces"

# Our own files
STATE_FILE = "state.json"  # the finished steps of a week
COACH_FILE = "coach.json"  # every seller's plan and lessons
DIAGNOSIS_FILE = "diagnosis.json"
RESULTS_FILE = "results.md"  # the whole run on one page
ASSIGN_LOG_FILE = "assign_log.json"
ADVANCE_FILE = "advance.json"  # only there when the week has moved
LESSON_LABELS_FILE = "labels.json"
CRITERIA_FILE = "criteria.json"
WITH_COACH_FILE = "with_coach.json"
WITHOUT_COACH_FILE = "without_coach.json"

# The server's data, saved every week
STATUS_FILE = "get_simulation_status.json"
WHOAMI_FILE = "whoami.json"
SKILLS_FILE = "list_competencies_and_skills.json"
USERS_FILE = "list_users.json"
SCORECARDS_FILE = "list_scorecard_evaluations.json"
ROLEPLAYS_FILE = "list_roleplay_sessions.json"
LESSONS_FILE = "list_learning_content.json"
ARCHIVED_LESSONS_FILE = "archived_content.json"
PROGRESS_FILE = "list_learning_content_progress.json"
TASKS_FILE = "list_tasks.json"

# --- Logging and tracing ---
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
LOG_FORMAT = "%(asctime)s %(levelname)-7s %(message)s"
LANGFUSE_ON = bool(os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))

# --- Working in parallel ---
AI_AT_ONCE = 8  # sellers, calls or labels that the AI works on together
READS_AT_ONCE = 8  # pages or calls we fetch together
SELLERS_WRITTEN_AT_ONCE = 4  # fewer, because every write is checked on the server

# --- The language model ---
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://openrouter.ai/api/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "openai/gpt-6-luna")  # reads the calls and labels the lessons
PLANNER_MODEL = os.getenv("PLANNER_MODEL") or LLM_MODEL  # the same model, unless you set another one
PICKER_MODEL = os.getenv("PICKER_MODEL") or LLM_MODEL
DOLLARS_PER_INPUT_TOKEN = 0.10 / 1_000_000  # GPT-6 Luna, December 2026: update with LLM_MODEL
DOLLARS_PER_OUTPUT_TOKEN = 0.50 / 1_000_000
LLM_TIMEOUT_SECONDS = 120
LLM_MAX_TOKENS = 6000
ANSWER_TRIES = 3  # an answer can be cut short or have the wrong shape
LLM_MAX_RETRIES = 6  # many sellers at once can hit the rate limit

# --- The MCP server ---
MCP_URL = os.getenv("MCP_URL", "")
MCP_TIMEOUT_SECONDS = 30
MCP_PAGE_SIZE = 100
MCP_MAX_RETRIES = 10  # about 1 in 100 reads gets a 503
MCP_FIRST_WAIT_SECONDS = 1  # doubles after every failed try: 1, 2, 4, 8, ...
MCP_LONGEST_WAIT_SECONDS = 30
MCP_RETRYABLE_TEXT = ("503", "unavailable", "timeout", "timed out")
ASSIGN_TRIES = 3  # the server sometimes says yes but saves nothing
DUE_DAYS = 7
ADVANCE_CHECKS = 15  # how often to look whether the week has moved
ADVANCE_WAIT_SECONDS = 2

READ_TOOLS = {
    "whoami",
    "list_users",
    "list_competencies_and_skills",
    "list_scorecard_evaluations",
    "list_roleplay_sessions",
    "list_learning_content",
    "list_learning_content_progress",
    "list_tasks",
    "get_simulation_status",
    "retrieve_calls",
}
WRITE_TOOLS = {"assign_content_to_users", "advance_week"}

# --- The weekly snapshot ---
SNAPSHOT_SINGLE = {  # file -> tool
    STATUS_FILE: "get_simulation_status",
    WHOAMI_FILE: "whoami",
    SKILLS_FILE: "list_competencies_and_skills",
}
SNAPSHOT_LISTS = {  # file -> (tool, arguments)
    USERS_FILE: ("list_users", {}),
    SCORECARDS_FILE: ("list_scorecard_evaluations", {}),
    ROLEPLAYS_FILE: ("list_roleplay_sessions", {}),
    LESSONS_FILE: ("list_learning_content", {}),
    PROGRESS_FILE: ("list_learning_content_progress", {}),
    TASKS_FILE: ("list_tasks", {}),
    ARCHIVED_LESSONS_FILE: ("list_learning_content", {"archive_status": "archived"}),
}

# --- Labelling lessons and scorecard lines ---
NO_SKILL = "none"
LINE_VOTES = 5  # a scorecard line affects many scores, so ask several times

# --- Scoring skills (scores run from 0 to 1) ---
WEAK_BELOW = 0.6  # 3 out of 5
MIN_SCORED_CALLS = 3  # fewer calls than this means low confidence
MAX_GAPS = 3  # skill gaps per seller in diagnosis.json
EVIDENCE_PER_GAP = 3
FOCUS_LIST_SIZE = 6

# --- Choosing the skills to work on ---
SKILLS_AT_ONCE = 3
RECENT_DAYS = 28  # a skill not scored for this long can't show progress

# --- Reading the calls ---
OFTEN_WRONG = 0.5  # from this share of calls a weak skill is always considered
CALLS_TO_READ = 6  # the seller's newest scored calls
MOMENTS_PER_SKILL = 3  # the newest bad moments that the course picker sees

# --- Is a skill growing? ---
NEW_DAYS = 14  # the last two weeks count as new
TREND_MIN_5 = 0.3  # smallest change, out of 5, that counts as growing or dropping
STUCK_FROM_WEEK = 2  # a skill needs two weeks of coaching before we call it stuck
TIMES_GIVEN = 2  # an unfinished lesson may be given once more
UNFINISHED_LONG_LIMIT = 2  # overdue or half-done long lessons before we give only short ones

# --- What the planner may decide ---
MAX_ROUNDS = 3  # orders the picker gets before we take its closest offer
AGENT_MAX_STEPS = 15
AGENT_LINES_PER_SKILL = 6  # the newest
AGENT_LOWEST_LINES = 3  # plus the lowest of the older ones

# --- The note on top of a plan made without the AI ---
PLAN_NOTES = {  # who made the plan -> why it is shorter than usual
    "baseline": "The AI planner gave no usable plan this week. This one uses only scores and call notes.",
    "inactive": "This seller is inactive, so no lessons were assigned.",
}

# --- Lessons ---
SKIP_TYPES = ("feedpost",)  # news posts, not lessons
SHORTLIST_SIZE = 10  # lessons per skill that the course picker reads
PATTERN_FROM = 3  # fewer lessons of one type than this say nothing about the seller
LONG_MINUTES = 45
LONG_TYPES = ("course", "learningpath")  # many cheat sheets also claim 45+ minutes

# --- Did a lesson help? ---
LESSON_WAIT_DAYS = 7  # time to use the lesson on real calls
MIN_AFTER_SCORES = 2
HELP_MIN_5 = 0.2  # smallest change, out of 5, that counts as helped or worse
SETTLE_DAYS = 14  # true_effect skips the first weeks, before coaching can show

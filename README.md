# Rep Coach Agent

Coaches every seller like a personal coach, week by week. A **planner agent** keeps one plan per seller, and a **course picker
agent** finds that week's lessons. **The AI decides, the code guards:** Python chooses the skills, checks every answer and does
every write.

## Run

```bash
uv venv --python 3.12 && uv pip install -r requirements.txt
cp .env.example .env                            # add your MCP URL and OpenRouter key
.venv/bin/python -m rep_coach.run --advance     # all 6 weeks
```

- Without `--advance` it assigns this week's lessons and stops. `--only "Name One,Name Two"` coaches just those sellers.
- Everything is saved in `artifacts/<date and time>/`: one readable plan per seller and week in
  `runs/week_N/plans/`, and every agent step in `runs/week_N/traces/`. Logs are in `logs/`.
- If it stops midway, run it again: it continues, and never assigns a lesson twice in a week. `--new` starts a new
  folder: use it when you switch to another server.
- Tests, offline and in seconds: `.venv/bin/pytest`
- **`diagnosis.json`** is made in week 0 of every run, for all sellers: `artifacts/<date and time>/diagnosis.json`.
- `workflow.ipynb` shows every stage for one seller.

**Read the code from `rep_coach/pipeline.py`.** `run_week` calls one step per line, and each step has its own file in `steps/`.
`agents/` holds the two agents and the guard, `seller/` and `week_data/` the scoring and rules without AI, `llms/` the model and
prompts, `server/` the MCP reads and writes, `helpers/` files, logs and errors, and `constant.py` every setting.

## How a week works

<img src="docs/architecture.svg" width="640" alt="The weekly loop, from start to end">

1. **Snapshot** the server's data. **Label** each lesson and scorecard line with a skill, once.
2. **Calls.** The AI reads each seller's 6 newest calls and notes what went wrong, with exact quotes.
3. **Choose 3 skills, in code.** From the 6 lowest skills under 3 out of 5 (plus any weak skill that went wrong on half of the calls),
   the one that went wrong on the most calls comes first. Then the company's priority decides, then the lowest score.
4. **Coach.** In a [LangGraph](https://langchain-ai.github.io/langgraph/) loop, the planner writes a plan and an order. The picker reads
   the 10 best open lessons per skill and matches them to the calls. If it can't fill the order, they talk, for at most 3 orders.
5. **Assign**, confirm each lesson in `list_tasks`, then **advance** the week, once.

Next week starts from new scores, new calls, what each seller finished and how each lesson worked for all sellers.

## Key decisions

- **Never trust the AI.** Evidence must belong to that seller, quotes must be in the transcript, and lessons must be open to them. If
  an agent fails, a rule-based plan takes over. If the AI fails for everyone, the run stops before sending anything.
- **Never trust a write.** An error can hide a success, and a success can save nothing. Only `list_tasks` counts.
- **Real calls only.** A score is the plain average of sales call marks. Sellers with too few scored calls start from their
  roleplays. New sellers without any start from the 3 skills the company weighs most and is weakest at.
- **Finished lessons never come back.** An unfinished one comes back once.
- **Built for hundreds of sellers:** 8 are coached at once. For tens of thousands of lessons I would add vector search.

## Evaluation

**Coaching helps a little: +0.07 out of 5 per coached skill.** 39 sellers, 6 weeks, GPT-6 Luna, 43 minutes, $1.51.

<img src="docs/scores.png" width="640" alt="Score of every seller before and after, green for up and red for down">

- **How:** the simulator repeats itself after a reset, so I compare the same seller, skill and dates with a run without coaching:
  `rep_coach.run --advance`, reset, `rep_coach.run --advance --no-coaching`, then `rep_coach.true_effect`.
- Of 187 skills, 68 ended higher, 118 the same and 1 lower. Scores went from 2.34 to 2.32, but **without coaching to 2.25.**
- **Finishing lessons is what helps:** skills with no finished lesson gained 0.01, with three or more 0.11. Sellers finished 373 of 553.
- **Limits:** one world and one run. Skills I never coached also differ by 0.02 between the runs, so part of the gain may be noise.
  Hugo Okafor has no gain figure, because the comparison run coached Hugo too.

## What I found in the data

- About a fifth of the skill tags disagree with our label, and 86 of 293 lessons have no tag. So we label lessons from their text.
- Lessons on one skill mostly share one description, so an exact match to a problem is only possible for roleplays.
- The catalog holds old copies of lessons under new IDs, and the server often answers with a 503.

## What didn't work

- **Comparing coached with uncoached sellers** in one run (`rep_coach.report`) showed about +0.3, far too good. We
  coach the weakest skills, so the two groups start from different scores. That is why I compare two runs instead.
- **A larger model** gave about the same gain in 5-seller runs, at about 20 times the price.
- **Rules for lesson length and type.** They predicted neither finishing nor improvement, so I removed the length rule.
- **The verdict on a single lesson** still uses that easy comparison and is too kind, so for the picker it only breaks ties.

## With more time

- Rank skills by how much coaching moved them so far, and find out how to get more lessons finished.
- Check the AI's skill labels by hand, and repeat the evaluation on more worlds.
- Three times a seller ran out of lessons. Empty places now go to a connected skill; I checked this only on the saved run.

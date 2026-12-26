# Rep Coach Agent

Coaches every seller like a personal coach, week by week. A **planner agent** keeps one plan per seller, and a
**course picker agent** finds that week's lessons. **The AI decides, the code guards:** Python chooses the skills,
checks every answer and does every write.

## Run

```bash
uv venv --python 3.12 && uv pip install -r requirements.txt
cp .env.example .env                            # add your MCP URL and OpenRouter key
.venv/bin/python -m rep_coach.run --advance     # all 6 weeks
.venv/bin/pytest                                # tests, offline
```

If it stops midway, run it again and it continues. Without `--advance` it assigns this week's lessons and stops.

**To see the results, open `artifacts/<date and time>/results.md`:** every seller's scores before and after, their lessons, and
links to each weekly plan. The same folder has `diagnosis.json` (week 0 gaps) and a trace of every agent step.

## Architecture

<img src="docs/architecture.svg" width="480" alt="The weekly loop, from start to end">

1. **Snapshot** the server's data and **label** each lesson and scorecard line with a skill.
2. **Read** each seller's 6 newest calls and note what went wrong, with exact quotes.
3. **Choose 3 skills** in code: weak skills that go wrong on the most calls come first.
4. **Coach:** the planner writes a plan and an order, and the picker finds the lessons that fit it best.
5. **Assign** the lessons, confirm each one on the server, then **advance** the week.

Next week starts from new scores and calls, what the seller finished, and how each lesson worked for all sellers.
To read the code, start at `run_week` in `rep_coach/pipeline.py`: it calls one step per line.

## Main decisions

- **Two agents, two jobs.** The planner thinks about the seller and never searches the catalog. The picker only matches lessons.
  If an order can't be filled, they talk, for at most 3 orders.
- **Code ranks the skills, not the AI.** The planner once moved a top skill down to third place. Now it works inside fixed rules.
- **Calls before scores.** A score says a skill is weak. A call shows the exact habit, and the picker matches lessons to it.
- **Never trust the AI.** The code checks all evidence, quotes and lessons. If an agent fails, a rule-based plan takes over.
- **Never trust a write.** An error can hide a success, and a success can save nothing. Only `list_tasks` counts.
- **A small model.** A larger one gave about the same gain in 5-seller tests, at about 20 times the price.

## Evaluation

**Coaching mostly keeps scores from falling, more than it raises them.** Without coaching, the average score fell by 0.09
out of 5. With coaching it fell by only 0.02. That is a gain of **+0.07 per coached skill**, and a second full run gave the
same. Each run takes about 42 minutes and costs $1.50.

<img src="docs/scores.png" width="480" alt="Score of every seller before and after, green for up and red for down">

- **How:** the simulator repeats itself after a reset, so I compare the same sellers, skills and dates with a run without coaching.
- **Result:** scores started at 2.34 and ended at 2.32 with coaching, 2.25 without. Of 187 skills, 68 ended higher than
  without coaching, 118 the same and 1 lower.
- **What helps:** skills with three or more finished lessons gained 0.11, those with none 0.01.
- **Sellers:** all 39 active sellers were coached. The chart shows 36, because 3 new sellers had no scored calls before week 0.
  Hugo Okafor has no gain, because the comparison run coached Hugo too.
- **Limit:** skills I never coached also differ by 0.02 between the runs, so part of the gain may be noise.

## What didn't work

- **Comparing coached with uncoached sellers** in one run showed about +0.3, far too good: the two groups start from different scores.
- **Rules for lesson length and type.** They predicted neither finishing nor improvement, so I removed all but one:
  a seller with two unfinished long lessons first gets only short ones.

## What I found in the data

- 86 of 293 lessons have no skill tag, and about a fifth of the tags look wrong. So the AI labels lessons from their text.
- Lessons on one skill mostly share one description. Only roleplays can match an exact problem.
- The catalog holds old copies of lessons under new IDs, and the server often answers with a 503.

## With more time

- **Learn how each seller likes to learn.** Ask them if they prefer video, reading, roleplay or short assets, and which teaching
  style. Today the picker only sees which types they finished before. Sellers finish only about two thirds of their lessons.
- **Know more about each lesson.** Most lessons on a skill share one description. With the real content, such as its topics,
  format and style, the picker could match a lesson to both the problem and the seller.
- **Test more.** Check the AI's skill labels by hand, and repeat the evaluation on more companies.

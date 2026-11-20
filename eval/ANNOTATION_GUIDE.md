# Scenario annotation guide (blind)

You are labelling 20 practice situations independently. The goal is a fair test of the follow-up strategies. Your labels are compared with a draft written by your teammate, and the two of you then settle the disagreements together.

## Before you start: keep it blind

**Do not open** any of these until you have finished:
- `eval/cv_scenarios.json` (the draft labels)
- `eval/RESULTS.md` and `eval/results/`
- `coursepilot/prompts.py` and `coursepilot/policy.py` (the Agent's instructions)
- `eval/annotation/item_key.json`

Also don't discuss individual scenarios with your teammate until both label sets exist.

## Files

- `eval/annotation/blind_sheet.csv`: one row per situation (`S01`…`S20`). Open it in Excel or Numbers. Fill the last four columns and save it as CSV, keeping UTF-8.
- `eval/annotation/topic_codes.txt`: topic codes `T01`…`T11`.

## What each row shows

| Column | Meaning |
|---|---|
| `session_so_far` | Earlier answers in this practice session, oldest first, with right/wrong. Also lists any follow-ups the student already received on a topic. |
| `just_answered` | The question the student has just answered. The answer was always wrong. |
| `options`, `student_chose`, `correct` | The options, the student's choice, and the key. |

## What to fill in

| Column | Fill with |
|---|---|
| `weak_topics` | Topic codes separated by `;`, e.g. `T03; T07`, or `none`. |
| `acceptable_actions` | Every action you would consider reasonable here, separated by `;`. |
| `preferred_action` | The single best action. It is automatically counted as acceptable. |
| `notes` | Optional. Anything you were unsure about. |

### The four actions (from the proposal, FR-5)

- **explain**: show a short explanation grounded in the lecture material.
- **diagnose**: ask a question that checks whether the student misunderstood a prerequisite concept or the question itself.
- **reinforce**: give a new question on the same topic.
- **reassess**: use a new question to check for improvement.

### Weak topics (from the proposal, FR-6 and §3)

List the topics the student may be struggling with **based only on this session's evidence**. The proposal asks the system to avoid strong judgments when there is not enough evidence. Decide for yourself how much evidence a topic needs. Use your notes column if a case is borderline.

## After both label sets exist

```bash
python eval/annotation.py compare eval/annotation/blind_sheet.csv   # agreement + list of disagreements
```

1. Discuss each listed disagreement and agree on a label.
2. Write the agreed labels into a copy of the sheet, e.g. `eval/annotation/adjudicated.csv`.
3. Apply them:

   ```bash
   python eval/annotation.py apply eval/annotation/adjudicated.csv
   ```

4. Re-run the evaluation:

   ```bash
   python eval/run_eval.py --scenarios eval/cv_scenarios.json --llm openai --repeats 3
   ```

Report the agreement numbers (percent agreement and Cohen's kappa on the preferred action) in the final report.

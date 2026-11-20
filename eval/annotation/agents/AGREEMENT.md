# Independent annotation: agreement

400 items in the pool; 400 labelled by all 3 annotators of their batch.

Annotators: 9 independent Claude Code subagents (3 per batch), each with its own item order, the written guideline (GUIDELINE.md) and no access to other annotations, the key, the Agent's prompts or outputs. The Agent under test uses a different model family (OpenAI).

| Batch | Items | Fleiss' κ | Unanimous | Majority confusion / plain / unclear |
|---|---|---|---|---|
| 1 | 132 | 0.83 | 116 (88%) | 49 / 82 / 1 |
| 2 | 143 | 0.84 | 126 (88%) | 67 / 76 / 0 |
| 3 | 125 | 0.77 | 103 (82%) | 59 / 65 / 1 |
| all | 400 | 0.82 | 345 (86%) | 175 / 223 / 2 |

## Calibration: earlier single-annotator labels (held-out sets 1 and 2) vs. the independent majority

Agreement: **57/58 (98%)**.

| Earlier label | Independent majority: confusion | plain | unclear |
|---|---|---|---|
| confusion | 32 | 1 | 0 |
| plain | 0 | 25 | 0 |

Disagreements:

- ocw_history t07q3 option B: earlier confusion, independent ['confusion', 'plain', 'plain'] — Another real event in Japanese Christianity.; Different event, wrong date.; Different event and date; no specific concept.

## Held-out set 3

228 tasks from unanimous, non-calibration items (114 unanimous confusion and 175 unanimous plain available; balanced to 114 each), 13 courses. Groups: {'control_slip': 42, 'control': 72, 'confusion': 82, 'confusion_slip': 32}.

## CV task set: independent re-annotation

39 distinct (question, chosen option) pairs of eval/tasks/tasks.jsonl, 3 independent annotators (Fleiss' κ = 0.85, unanimous 35/39). Majority: 16 confusion, 22 plain, 1 unclear. build_tasks.py takes every task's confusion label from this majority.

# eval/: how CoursePilot is evaluated

| Folder / file | What it holds |
|---|---|
| `harness.py` | Main runner: one full follow-up loop per task, any set of strategies; accuracy, calls, tokens, latency, pass@k, traces |
| `safety.py` | Safety runner: 50 hostile texts through the real follow-up loop, plus 22 code checks (hijacked model output, hostile input); code-graded pass rate |
| `stats.py` | Bootstrap confidence intervals over tasks (paired differences between strategies) |
| `simulate_learners.py` | Closed loop: the same wrong answer from a learner with the misconception and from one who slipped |
| `class_sim.py` | Class-scale cost: N students make the same wrong answer (class-wide cache) |
| `annotation.py` | The written annotation rules (`rule_labels`) shared by the builders, and `check` |
| `builders/` | Generate the task sets (`build_tasks.py`), the annotation pool and consensus (`build_annotation_pool.py`, `aggregate_annotations.py`), re-grade runs after a label change (`regrade_runs.py`), the cost summary with CIs (`build_cost_summary.py`), the report card with accuracy, pass^3, cost, latency and safety (`build_report_card.py`), course fixtures and audits |
| `tasks/` | `tasks_heldout3.jsonl` (main test: 228 tasks, 13 courses, unanimous independent labels), `tasks.jsonl` (CV course, 50 tasks), `cv_scenarios.json` (the 20 CV situations `build_tasks.py` starts from), `safety.jsonl` (72 safety tests, built by `builders/build_safety.py`) |
| `fixtures/` | Course fixtures: frozen topics and questions (`cv_course.json`, `fixture_course.json`, `courses/*.json`); lecture text is re-extracted from `test_slide_docs/` and hash-checked |
| `annotation/agents/` | Annotator guideline, item batches, the 9 + 3 independent annotator outputs, consensus files, calibration items, `AGREEMENT.md` |
| `reports/` | `RESULTS.md` (all results and caveats) and `cost_summary.json` (read by the Agent Lab), `safety_report.md` (latest safety run) |
| `results/` | Raw run outputs: CSV, traces, reports (gitignored) |

All commands run from the project root, e.g. `python eval/harness.py --tasks eval/tasks/tasks_heldout3.jsonl --llm openai`.

Safety: `python eval/builders/build_safety.py && python eval/safety.py --llm openai --runs 3` (about 350 loops; without `--llm` it runs offline on a stub to check the runner).

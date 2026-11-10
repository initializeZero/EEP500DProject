# CoursePilot

A course-grounded adaptive practice assistant (EE P 500D final project, Xianzhe Li & Weitao Yan).

Students upload lecture PDFs/PPTX. CoursePilot extracts text with page or slide numbers, generates four-option multiple-choice questions with stored answer keys and sources, grades them deterministically, and after a wrong answer picks one follow-up: **explain**, **diagnose**, **reinforce** or **reassess**. The research question compares a **rule-based baseline** with a **single-step Agent** on annotated scenarios.

## Setup

```bash
source /Users/schwarzero/EEP500D/.venv/bin/activate
pip install -r requirements.txt
echo 'OPENAI_API_KEY=sk-...' > .env   # or export it; .env is gitignored
export COURSEPILOT_MODEL=gpt-5.6-luna  # optional; this is the default
```

## Run

```bash
streamlit run app.py                      # demo UI
python -m pytest -q                       # offline tests (no API key needed)
python eval/run_eval.py                   # dry run of the evaluation harness (stub LLM)
python eval/run_eval.py --llm openai      # real baseline vs Agent comparison
python scripts/smoke_real.py              # live run on test_slide_docs/2026-*.pdf (both strategies)
```

## Layout

| Path | What | Owner (proposal §7) |
|---|---|---|
| `coursepilot/models.py` | Shared data structures: `MaterialChunk`, `Question`, `Attempt`, `TopicState`, `Decision`, `Action` | shared |
| `coursepilot/parsing.py` | PDF (PyMuPDF) / PPTX (python-pptx) → chunks with page/slide refs; 5-file limit; empty-page reporting | member 1 |
| `coursepilot/retrieval.py` | TF-IDF + optional MiniLM embedding index | member 1 |
| `coursepilot/generation.py` | Topic extraction, grounded MCQ generation with validation/flagging, grounded explanations | member 1 |
| `coursepilot/grading.py` | Deterministic grading against the stored key (no LLM) | member 1 |
| `coursepilot/state.py` | Append-only answer history, conservative topic status rules, summary, JSON save/load | member 2 |
| `coursepilot/policy.py` | `RuleBasedPolicy` and `AgentPolicy` (fixed action set, validated JSON, fallback to baseline) | member 2 |
| `coursepilot/workflow.py` | `QuizController`: initial quiz → grade → follow-up → reassess → summary | member 2 |
| `coursepilot/prompts.py` | All prompts; lecture text wrapped in `<lecture_material>` and treated as untrusted | shared |
| `coursepilot/llm.py` | OpenAI Responses API wrapper with call/latency meter; `ScriptedLLM` for tests | shared |
| `app.py` | Streamlit UI | member 2 |
| `eval/` | Fixture course, annotated scenarios, `run_eval.py` | member 2 |
| `tests/` | Offline unit + end-to-end workflow tests | shared |

## Practice loop

1. Initial quiz: one question per topic, up to the chosen length. With more topics than questions, the topics with the most material are chosen.
2. Correct answer → topic status updated. If it was a diagnostic/reinforcement question, a **reassessment** question follows.
3. Wrong answer → the policy picks an action from the fixed set:
   - `explain` → grounded explanation, then a reinforcement question (this is exactly the baseline).
   - `diagnose` / `reinforce` / `reassess` → a new question of that purpose on the same topic.
   Follow-up questions are anchored to the missed question: they use its sources and nearest chunks, so they test the same concept.
4. At most 3 follow-ups per topic; after that the topic is marked for review.

Topic status (`state.topic_status`) never makes a firm call from one answer: 1 correct → *insufficient evidence*, 1 wrong → *review recommended*, last two wrong → *needs practice*, last two right → *possibly mastered*.

## Safety and reliability choices

- Grading never calls a model.
- The Agent can only return one of four actions. Its topic is pinned to the current question, and it may cite only chunk ids it was shown. Anything else falls back to the baseline and is logged as `agent→fallback`.
- Generated questions are rejected if malformed (not 4 distinct options, bad key) and **flagged** if they cite no valid chunk or the correct answer shares no content words with its sources.
- Explanations report `supported: false` ("materials insufficient") rather than inventing facts.

## Evaluation

`eval/scenarios.json` holds scenarios annotated in advance with `expected_weak_topics`, `acceptable_actions` and `preferred_action`. `run_eval.py` runs both strategies on the same state and reports:

- action acceptable / preferred
- weak-topic exact match
- citations on topic
- model calls and seconds per loop
- grading sanity check

`eval/fixture_course.json` is a **placeholder** course. To evaluate on the real course: run the app, download the session JSON, copy its chunks/questions into a fixture, and write ~20 scenarios.

> Note: weak-topic identification currently comes from the shared rule in `state.py`, so it scores the same for both strategies. If the team wants the Agent to be compared on it, the Agent output needs a `weak_topics` field.

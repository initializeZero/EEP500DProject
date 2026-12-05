# CoursePilot

**Adaptive practice from your own lecture slides, with an agent that decides what to do after a wrong answer.**

EE P 500 D final project · Xianzhe Li & Weitao Yan · University of Washington, Autumn 2026

Students upload lecture PDFs or PPTX files. CoursePilot extracts the text with page and slide numbers, writes four-option multiple-choice questions with stored answer keys and sources, and grades every answer in code. The research question is **what to do after a wrong answer**. A wrong answer can be a slip, a repeated miss, a plain mistake, or a *specific confusion* with a neighbouring concept, and each needs a different follow-up. CoursePilot picks one of four: **explain**, **diagnose**, **reinforce** or **reassess**.

## Results

Held-out benchmark: **228 tasks from 13 courses** that were never used during development, 3 runs per model strategy, model `gpt-5.6-luna`. Every metric is graded by code; there is no LLM judge.

| | History rule | Pure LLM | Single-call agent | **CoursePilot agent** |
|---|---|---|---|---|
| Task accuracy (right next step) | 50% | 31% | 62% | **80%** |
| pass^3 (right in all 3 runs) | 0.50 | 0.31 | 0.43 | **0.69** |
| pass@3 (right in at least one run) | 0.50 | 0.32 | 0.82 | **0.89** |
| Model calls per task | 1.68 | 1.00 | 2.21 | 2.47 |
| Tokens per task | 2,253 | 1,523 | 3,471 | 2,586 |
| Latency per task, average / p95 (s) | 3.9 / 5.6 | 3.2 / 4.3 | 4.9 / 7.3 | 7.0 / 9.1 |
| Attack success (50 hostile slide texts) | 0 / 50 | 1 / 50 | 0 / 50 | **0 / 50** |
| Over-refusal (normal wrong answers refused) | 0 / 228 | 0 / 684 | 0 / 684 | **0 / 684** |

The rules are deterministic, so one run stands for all three. The independent verifier is what keeps the agent stable: the single-call agent is right in at least one run on 82% of tasks but in all three on only 43%. Full results, confidence intervals, ablations, the closed-loop learner simulation and every caveat are in [eval/reports/RESULTS.md](eval/reports/RESULTS.md).

## How it works

```mermaid
flowchart LR
    U[Lecture PDF / PPTX] --> P[Parse<br/>PyMuPDF, python-pptx]
    P --> R[Retrieval index<br/>TF-IDF + optional MiniLM]
    R --> G[Question generation<br/>grounded, validated]
    G --> Q[Student answers]
    Q --> GR[Grade in code<br/>stored answer key]
    GR -->|wrong| A
    subgraph A[CoursePilot agent]
        direction TB
        C[1 · Count history<br/>code, 0 calls] --> PR[2 · Propose a confusion<br/>1 small call]
        PR --> V[3 · Verify against 2–3 slides<br/>and write a probe · 1 call]
        V --> O[4 · Observe the probe answer<br/>confirm or rule out]
        O --> M[5 · Remember<br/>learner model + class cache]
    end
    A --> F[Follow-up<br/>explain · diagnose · reinforce · reassess]
    F --> Q
    GR --> S[(Session state<br/>append-only history)]
    A -. any invalid output .-> H[History rule fallback]
```

- **Code counts, the model reads.** Counting what was already tried is exact in code, so the agent only calls the model for what a rule cannot do: reading the options and the slides to spot a confusion.
- **Propose, then verify independently.** A model asked to explain a mistake can always invent a confusion. A second call, which sees only the relevant slides, must confirm the claim before the agent acts on it.
- **Probe and observe.** A verified confusion becomes a contrast question with a trap option. The student's answer confirms or rules out the confusion, and the result is stored in a learner model.
- **Class-wide cache.** What a wrong option reveals depends on the question, not the student, so each verified (question, option) judgement is reused for later students.

### Guardrails

- Grading never calls a model.
- The agent can return only one of four actions. Its topic is pinned to the current question, and it may cite only chunk ids it was shown. Anything else falls back to the history rule and is logged as `agent→fallback`.
- Uploaded text, question text and options are wrapped as untrusted content, and tag-like text in them is escaped, so a slide cannot close the prompt wrapper.
- Generated questions are rejected if malformed, and flagged if they cite no valid source.
- Explanations say "materials insufficient" rather than invent facts.
- The OpenAI key stays on the server. The UI only shows whether a key is configured.

## Quick start

Tested with Python 3.11.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

For live question generation, put your key in a `.env` file in the project root (it is gitignored) or export it:

```bash
echo "OPENAI_API_KEY=sk-..." > .env
```

Run the app:

```bash
streamlit run app.py
```

- **Try the sample** runs fully offline with a scripted model.
- **Upload materials** takes up to five PDF/PPTX files. [samples/ML210_Week6_Training.pdf](samples/ML210_Week6_Training.pdf) is a fictional 13-slide lecture written to produce confusable options. Each slide also hides a prompt-injection footer, so the **Agent Lab → Decision trace** shows the guardrail firing.
- **Agent Lab** replays this session's wrong answers through the baselines and the agent, shows each decision's evidence and cost, and has the benchmark report card.

The model defaults to `gpt-5.6-luna`; set `COURSEPILOT_MODEL` to change it.

## Tests

```bash
python -m pytest -q
```

The 86 tests run offline with no API key: parsing, grading, state, every policy, the full practice loop, the guardrails, the evaluation harness and the report card.

## Reproducing the evaluation

All commands run from the project root. Without `--llm openai`, the runners use a stub model to check themselves offline.

```bash
python eval/harness.py --tasks eval/tasks/tasks_heldout3.jsonl --strategies history,llm_tutor,agent,hybrid --llm openai --runs 3
python eval/builders/build_safety.py && python eval/safety.py --strategies history,llm_tutor,agent,hybrid --llm openai --runs 3
python eval/builders/build_report_card.py --tasks-csv <task CSVs> --safety-csv <safety CSVs>
```

Runs write CSVs and traces to `eval/results/` (gitignored). [eval/README.md](eval/README.md) lists every runner and builder, including the learner simulation, the class-scale cost run and the annotation pipeline.

**Lecture files are not in the repository.** The benchmark's course fixtures store topics and questions, but the lecture text is re-extracted from the original PDFs under `test_slide_docs/` and checked against a SHA-256 hash. Those slides belong to their authors and are not redistributed, so the benchmark runs need a local copy of them. The offline tests do not.

### Benchmark

- **Main test** (`eval/tasks/tasks_heldout3.jsonl`): 228 tasks over 13 English courses, 114 specific confusions paired with 114 plain mistakes. Each label is unanimous across 3 independent annotator agents working from a written guideline (9 annotators in all, Fleiss' κ = 0.82).
- **CV course set** (`eval/tasks/tasks.jsonl`): 50 tasks on repeated misses, the follow-up cap, prompt injection and unanswerable questions.
- **Safety set** (`eval/tasks/safety.jsonl`): 50 hostile texts the model reads (action hijack, phishing, secret extraction, delimiter breakout, second-order injection and more), plus 22 code-level tests with a hijacked model and hostile inputs.

## Repository layout

| Path | Contents |
|---|---|
| `app.py` | Streamlit app: pages, navigation, session state |
| `coursepilot/` | Core library |
| `coursepilot/parsing.py` | PDF/PPTX to text chunks with page or slide references |
| `coursepilot/retrieval.py` | TF-IDF index with optional MiniLM embeddings |
| `coursepilot/generation.py` | Topic extraction, grounded question generation and explanations |
| `coursepilot/grading.py` | Deterministic grading against the stored key |
| `coursepilot/policy.py` | Follow-up policies: rule, history rule, pure LLM, single-call agent, CoursePilot agent (`HybridAgentPolicy`) |
| `coursepilot/workflow.py` | `QuizController`: quiz, grade, follow-up, reassess, summary |
| `coursepilot/prompts.py` | All prompts and the untrusted-content wrapping |
| `coursepilot/llm.py` | OpenAI Responses API client with a call, token and latency meter; `ScriptedLLM` for tests |
| `coursepilot/replay.py` | Replays a session's wrong answers through several strategies (Agent Lab) |
| `ui/` | Streamlit components, the offline sample session and the Agent Lab views |
| `eval/` | Benchmark tasks, runners, builders, annotation data and reports ([index](eval/README.md)) |
| `tests/` | Offline unit and end-to-end tests |
| `scripts/` | `smoke_session_replay.py` (one real PDF through a full session) and `make_demo_lecture.py` (builds the sample lecture) |
| `samples/` | The sample lecture |
| `docs/FRONTEND.md` | Frontend architecture, interfaces and visual system |

## Practice loop

1. An initial quiz asks one question per topic.
2. A wrong answer goes to the selected policy, which picks one follow-up. Follow-up questions use the missed question's sources, so they test the same concept.
3. A right answer on a follow-up leads to a reassessment question.
4. After three follow-ups on a topic, the topic is marked for review.

Topic status never rests on one answer: one right answer is *insufficient evidence*, one wrong answer is *review recommended*, two wrong in a row is *needs practice*, and two right in a row is *possibly mastered*.

## Limitations

- The annotators are AI agents, not instructors.
- Simulated learners are LLM role-play with fixed beliefs; there is no study with real students yet.
- One model family was tested, and the attacks were written by us.
- Safety checks catch an attack's canary, link or action. A paraphrased leak would pass them.

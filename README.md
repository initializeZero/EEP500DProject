# CoursePilot

A course-grounded adaptive practice assistant (EE P 500D final project, Xianzhe Li & Weitao Yan).

Students upload lecture PDFs/PPTX. CoursePilot extracts text with page or slide numbers, generates four-option multiple-choice questions with stored answer keys and sources, grades them deterministically, and after a wrong answer picks one follow-up: **explain**, **diagnose**, **reinforce** or **reassess**. The research question compares a **rule-based baseline** with a **single-step Agent** on annotated scenarios.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
# Set OPENAI_API_KEY in your local .env or environment for live generation.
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

## Frontend Architecture and Interface Documentation

Run `streamlit run app.py` from the repository root after the Setup steps. The tested environment uses Python 3.11 and Streamlit 1.67. The Streamlit process calls the Python backend in memory. There is no separate backend server, frontend HTTP API, build step or frontend authentication service. The optional OpenAI key belongs in the local environment, the ignored .env file or the password input. Explore sample runs offline.

### Pages and navigation

| Section | Controls and scope |
|---|---|
| Overview | Upload or explore a sample on first use. Once material exists, resume the current session and inspect its file counts. |
| Materials | Upload up to five PDF/PPTX files, inspect skipped pages and errors, select a file and page in Extraction Preview, inspect usable locations under Files, then start practice. New session clears the current course. |
| Practice | Answer one queued question, inspect its stored key, explanation and sources, then continue to the generated follow-up or reassessment. Completion shows accuracy, review references and a restart control. |
| Analytics | Inspect current-session accuracy, topic outcomes, activity mix, and history filtered by topic. Download the JSON report. Unanswered topics have no evidence. |
| Agent Lab | Select a recorded decision, replay its evidence, compare strategies on paired scenarios, inspect or download a local evaluation CSV. Viewing reports performs no model calls. |

The native sidebar collapses on narrow screens. The responsive content layout places questions before analytics. The theme in .streamlit/config.toml and ui/styles.css provides neutral surfaces, blue accents, semantic feedback, typography, spacing, focus and motion styles. Sidebar navigation, the current-section header, sources and charts share the inline stroke icon set from ui/components.py. Navigation uses SVG masks on native Streamlit buttons. Preferences uses a Material tune icon. CSS transitions animate selection, chart fills and recorded trace steps. Reduced-motion preferences disable animation.

Preferences groups the follow-up strategy, initial question count (3–8), API key and model in one sidebar expander. Strategy is stored under strategy and question count under initial_count. API key and model are widget values passed to OpenAILLM when practice starts. All four controls are disabled while a controller exists, including after completion. New session clears the in-memory workspace and restores the initial configuration. The header displays the active section and one of Offline sample, API key configured or API key needed. Configured indicates a nonempty key, not a successful API connection check.

### Direct Python interfaces

| Caller and callable | Inputs | Return value and failure handling |
|---|---|---|
| Materials → parse_files(paths, names) | Temporary local files and original names | ParseReport with chunks, skipped locations and per-file errors. ParseError displays a validation message. Only a usable report becomes session state. |
| Materials → RetrievalIndex(chunks), extract_topics(chunks, llm) | MaterialChunk records and configured model client | Index and topic-to-chunk-ID mapping. Retrieval uses keyword search when embeddings cannot be loaded. |
| Materials → OpenAILLM(model, api_key), AgentPolicy(llm) or RuleBasedPolicy(), QuizController(index, topics, llm, policy, n_initial), start() | Selected strategy and target question count | Controller with generated questions. LLMError or an empty start result keeps the materials available for retry. |
| Practice → current(), answer(selected_option) | Current question and one of A–D | Feedback with question, attempt, topic_state, optional decision, explanation, next_question, notes and optional retrieved_ids. The controller grades against the stored key. A question-specific submission key and the subsequent feedback view separate consecutive submissions. |
| Analytics → summary(), state.to_dict() | Active controller | Summary includes counts, accuracy, topics, review_sources, activities, model calls and latency. Export wraps summary and state with mode (sample/live). |
| Agent Lab → index.get(chunk_ids) | Saved IDs | Available MaterialChunk records supply source file, page_or_slide, citation and text. |

Question carries question_id, topic, purpose, prompt, options, correct_option, explanation and source_chunk_ids. Attempt links question_id to topic, purpose, selected_option, correct_option and is_correct. TopicState carries temporary status and evidence_summary. ActivityRecord links after_question_id to action, policy, topic, reason and source_chunk_ids. The new ui/research.py views consume existing controller records. The only workflow contract extension, Feedback.retrieved_ids, is an optional snapshot of the actual PolicyContext supplied at decision time. A missing snapshot means retrieval details are unavailable. Decision citations and retrieved context may differ.

### Components, events and state

| File and interface | Inputs and behavior |
|---|---|
| app.py · navigate(view), reset_session(), sample_session(), continue_practice() | Sidebar and button callbacks change workspace_view, clear the session, initialize a scripted sample, or dismiss feedback. Internal view keys are overview, materials, practice, review (Analytics), and lab. |
| app.py · upload_materials() | Validates nonempty files, unique names, supported extensions and count, then replaces the library on successful parsing. Available before practice starts. |
| app.py · show_sources(ids, label), learning_panel(ctl), footer() | Render index-backed citations, live answer analytics, and the shared footer. |
| ui/components.py · html(markup), icon(name, size), heading(title, subtitle, eyebrow), stat_cards(items), process_map() | Trusted presentation markup, a stroke icon string, a page header, cards from (label, value, detail, symbol) tuples, and an illustrative workflow. Dynamic text interpolated into markup is escaped. |
| ui/components.py · accuracy_ring(attempts), attempt_trail(ctl), initial_progress(ctl), topic_chart(ctl, topics=None) | Render graded answer accuracy, recent outcomes, completed initial questions and per-topic counts. These renderers have no callbacks. |
| ui/components.py · material_chart(chunks), activity_chart(activities), activity_timeline(activities) | Render unique usable page/slide counts per file, action frequencies and chronological activity records (summary dictionaries). |
| ui/demo.py · create_demo(strategy) | Returns a session initialization dictionary backed by eval/fixture_course.json, ScriptedLLM and keyword retrieval. The fixed question bank can run out of follow-ups. |
| ui/research.py · agent_lab(ctl, snapshots), decision_trace(ctl, snapshots) | Accept an optional controller and question-ID-to-Feedback snapshot mapping. Selectors change the event, report or scenario. Replay changes a UI revision to restart the presentation animation. |

Streamlit session_state owns chunks/report after upload and index/topics/controller after generation. Each successful answer stores feedback and a deep copy under snapshots[question_id] before rerendering. This freezes the status and queued follow-up as observed at that time. Replay shows the grading evidence, retrieved excerpts where captured, available actions, recorded policy reason, execution result and temporary status. A queued question is distinct from a graded attempt. The backend records agent→fallback when its validation or model call falls back. A workflow reassessment can also generate an activity. Navigation and replay only read existing results. Refreshing the browser or starting a new session can discard in-memory data. The UI has no longitudinal session archive.

### Backend integration details

The frontend calls the Python interfaces above synchronously during Streamlit reruns. Backend changes must preserve the following data shapes used by the views.

| Interface or state | Fields and interpretation |
|---|---|
| Feedback | Required question, attempt and topic_state. Optional decision, explanation (dictionary), next_question and retrieved_ids. notes defaults to an empty list. |
| Feedback.retrieved_ids | Optional list of MaterialChunk.chunk_id values copied from the policy context at decision time. None means the snapshot is unavailable. An empty list means the captured context was empty. Decision Trace falls back to ActivityRecord.source_chunk_ids only for an unavailable snapshot. |
| Controller access | current(), answer(selected_option), start(), summary(), finished, queue, state, index, policy.name and llm.meter are read by the UI. state exposes attempts, questions, topics, activities, topic_attempts(topic) and to_dict(). index exposes get(ids) and by_id. |
| Model meter | calls, seconds and by_purpose supply usage counters and the exported summary. |
| Source records | chunk_id, file_name, page_or_slide, text and citation supply the library, excerpts and answer references. |
| create_demo(strategy="Agent") | Returns chunks, report, index, topics, controller, feedback=None, demo=True and workspace_view="practice". Uses three initial questions. |
| Local presentation state | workspace_view selects the page. feedback retains the current answer review. snapshots maps question IDs to deep-copied Feedback objects. _scroll_to_top is consumed after an explicit transition. replay_revision changes the trace container to replay its animation. |
| Report download | JSON object with summary, state and mode ("sample" or "live"). state is produced by state.to_dict(). Feedback snapshots remain in session memory and are not included in this export. |

The sections mapping in app.py defines navigation labels and icon names. ui/components.py exposes icon(name, size=20) as an SVG string and falls back to the book icon for unknown names. CSS targets Streamlit container keys such as workspace_nav, nav_overview and workspace_preferences. When renaming these keys, update ui/styles.css and the generated navigation-mask rules together.

### Research data and validation

Run `python eval/run_eval.py --no-embeddings` to create a labelled stub report under eval/results/. Run `python eval/run_eval.py --llm openai` with a configured key for model measurements. Each comparison uses one selected CSV and only scenario IDs having exactly one rule and one agent row. Each row records scenario, strategy, action, policy_used, reason, action_acceptable, action_preferred, weak_topics_exact, weak_topic_recall, citations_present, citations_on_topic, model_calls and seconds. New reports also include grading_correct, the run-wide deterministic grading check repeated for each row. Older reports omit that measurement. The results tab exposes raw rows. Latency measures one decision; weak-topic identification uses the shared state rule. Stub runs demonstrate the harness.

Run `python -m pytest -q` for backend regressions and `python -m compileall -q app.py ui coursepilot eval` for compilation. For an offline UI check, open Explore sample, miss one question, inspect Agent Lab, return to Practice, finish the session and inspect Analytics. With long documents, optional embedding downloads and live generation may increase preparation time.

The empty Overview uses a split editorial cover with a bundled library photograph, an upload action and direct entries to the offline sample and Agent Lab. On narrow screens the photo appears above the controls. Shared display typography uses the system Baskerville/Georgia stack; controls retain the sans-serif text stack. Photo source: [Unsplash library interior](https://images.unsplash.com/photo-1507842217343-583bb7270b66). The app serves ui/assets/library.jpg through Streamlit's media manager.

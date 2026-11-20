# CoursePilot

A course-grounded adaptive practice assistant (EE P 500D final project, Xianzhe Li & Weitao Yan).

Students upload lecture PDFs/PPTX. CoursePilot extracts text with page or slide numbers, generates four-option multiple-choice questions with stored answer keys and sources, grades them deterministically, and after a wrong answer picks one follow-up: **explain**, **diagnose**, **reinforce** or **reassess**. The research question compares a **rule-based baseline** with a **single-step Agent** on annotated scenarios.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then fill in the keys you use (.env is gitignored)
```

Two model providers are supported. All configuration stays on the server in `.env`; the UI only shows whether a key is set.

| Provider | API | Settings in `.env` |
|---|---|---|
| `openai` | OpenAI Responses API | `OPENAI_API_KEY`, optional `COURSEPILOT_MODEL` (default `gpt-5.6-luna`) |
| `custom` | Any OpenAI-compatible server, Chat Completions | `CUSTOM_API_KEY` (enables it), optional `CUSTOM_API_BASE_URL` (default `http://127.0.0.1:3425/v1`) and `CUSTOM_API_MODEL` |

`COURSEPILOT_PROVIDER` (`openai` or `custom`) sets the default for the app and the scripts. In the app, pick the provider in Settings. For the custom provider, the model list is fetched server-side from its `/models` endpoint.

## Run

```bash
streamlit run app.py                      # demo UI
python -m pytest -q                       # offline tests (no API key needed)
python eval/run_eval.py                   # dry run of the evaluation harness (stub LLM)
python eval/run_eval.py --llm openai      # real baseline vs Agent comparison (--llm custom for the compatible API)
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

`eval/fixture_course.json` is a small placeholder course used by the tests. The real-course evaluation uses `eval/cv_course.json` (built by `eval/build_course_fixture.py`; stores hashes, not lecture text) and the 20 scenarios in `eval/cv_scenarios.json`:

```bash
python eval/run_eval.py --scenarios eval/cv_scenarios.json --llm openai --repeats 3
python eval/audit.py make            # human audit sheet of questions + explanations (eval/audit/, gitignored)
python eval/audit.py score eval/audit/<file>.csv
```

Current results and threats to validity: [eval/RESULTS.md](eval/RESULTS.md).

### Take-home harness (`tasks.jsonl`)

`eval/tasks.jsonl` holds 50 tasks in the Week 6 take-home format (`id`, `type`, `question`, `expected_call` / `expected` / `rubric`). It includes the 20 scenarios above (t01–t20), 22 new scenario tasks, 5 edge cases (flagged question, long session, repeated question, prompt injection in the material, follow-up cap) and 3 unanswerable tasks (concepts absent from the lectures). `eval/build_tasks.py` generates the file and derives every label from the written annotation rules; edit it, not the JSONL.

`eval/harness.py` runs one full follow-up loop per task (`QuizController.answer`: policy decision, then the explanation and/or next question) for the baseline and the Agent. It reports accuracy, average turns (model calls), average and p95 latency, average tokens, pass@k / pass^k over repeated Agent runs, the tasks that flip, and every failure. A trace of every model call goes to `eval/results/*_traces.jsonl`.

```bash
python eval/build_tasks.py                      # regenerate eval/tasks.jsonl
python eval/harness.py                          # offline dry run (stub LLM)
python eval/harness.py --llm openai --runs 3    # baseline once, Agent 3 times (needs test_slide_docs/ and a key)
python eval/harness.py --llm custom --model codex/gpt-5.6-luna --runs 3   # same, through the OpenAI-compatible API
python eval/build_multi_tasks.py                # 60 tasks over six more courses (eval/courses/*.json)
python eval/harness.py --tasks eval/tasks_multi.jsonl --llm openai --runs 3
python eval/build_multi_tasks.py --set ocw      # 80 tasks over eight MIT OCW intro courses (CC BY-NC-SA)
python eval/harness.py --tasks eval/tasks_ocw.jsonl --llm openai --runs 3
```

A task may name its own course fixture (`"course": "eval/courses/<slug>.json"`). The harness then loads each course once and adds a per-course table to the report. The extra fixtures are built with `eval/build_course_fixture.py` (`--basic` asks for introductory-level questions; used for the OCW courses) from slides in `test_slide_docs/<slug>/`, which stay out of git.

Both strategies name weak topics: the baseline applies the status rule in `state.py`; the Agent returns `weak_topics` judged from the raw answer record. The Agent's list is advisory and never changes topic status.

## Frontend Architecture and Interface Documentation

Run `streamlit run app.py` from the repository root after the Setup steps. The tested environment uses Python 3.11 and Streamlit 1.67. The Streamlit process calls the Python backend in memory. There is no separate backend server, frontend HTTP API, build step or frontend authentication service. API keys and the custom endpoint URL live only on the server: set them in the environment or the ignored .env file (see Setup). The UI never renders them, not even masked; it shows only whether a key is configured. Try the sample runs offline.

### Pages and navigation

| Section | Controls and scope |
|---|---|
| Overview | On first use, a cover with one headline, Upload materials / Try the sample, a graded example sheet that marks itself during the opening animation, and three skimmable steps. Agent Lab is reached from its tab (hover text explains it). Once material exists, the study desk shows the next step and the grade table. |
| Materials | Upload up to five PDF/PPTX files, inspect skipped pages and errors, select a file and page in Extraction Preview, inspect usable locations under Files, then start practice. To switch courses, use New session in the desk toolbar, which clears the current course. |
| Practice | Answer one queued question, inspect its stored key, explanation and sources, then continue to the generated follow-up or reassessment. The review shows one answer note (plus the materials explanation only when it differs) and one Sources expander. Before the first answer the right column is a single note. Completion shows the handwritten score comment, review references, Open analytics and a restart control. |
| Analytics | Inspect current-session score, topic outcomes (filterable in place), activity mix, and history filtered by topic. Download the JSON report. Unanswered topics have no evidence. |
| Agent Lab | Select a recorded decision, replay its evidence, compare strategies on paired scenarios, inspect or download a local evaluation CSV. Viewing reports performs no model calls. |

There is no sidebar. A masthead at the top holds the brand and the five sections as folder-divider tabs. Low-priority status and tools are not in the page flow. A floating desk toolbar (key desk_tools, fixed to the bottom-right corner; a full-width bar on phones) shows the connection mode, the file count, a "Sample · not graded" stamp for offline sessions, the Settings popover and New session. The tab numbers (01–05) come from a CSS counter on the native Streamlit buttons, so the tabs stay keyboard accessible. On narrow screens the tabs scroll sideways on their own row, the active tab is scrolled into view, and Settings and New session become icon buttons. The responsive layout places each question before its grading table. The visual system is a marked exam paper (see "Visual system" below). Every page renders inside a container keyed by view (and, on Practice, by question step), so switching pages replays a short page-turn animation (fade, lift, slight tilt, blur-in, about 0.55 s), and sheets cascade in after it. CSS animations also draw the red-pen marks, highlighter fills and recorded trace steps. Marks are styled in their final state, and animations only supply the starting frame, so reduced-motion users (all animation disabled) still see every mark.

The Settings popover (key workspace_preferences) groups the follow-up strategy, initial question count (3–8), the provider (OpenAI or Custom), its server key status and the model. Strategy is stored under strategy, question count under initial_count and provider under provider. For the custom provider the model is a select box filled from the provider's /models endpoint (fetched server-side, cached 5 minutes); otherwise it is a text input. Provider and model are passed to make_llm when practice starts; keys and the endpoint URL are read server-side and never pass through a widget. The controls are disabled while a controller exists, including after completion. New session clears the in-memory workspace and restores the initial configuration. The desk toolbar status shows one of Offline sample, API key configured or API key needed, plus the library's file count once materials exist. Configured indicates a nonempty server-side key, not a successful API connection check.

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
| app.py · navigate(view), reset_session(), sample_session(), continue_practice() | Tab and button callbacks change workspace_view, clear the session, initialize a scripted sample, or dismiss feedback. Internal view keys are overview, materials, practice, review (Analytics), and lab. |
| app.py · upload_materials() | Validates nonempty files, unique names, supported extensions and count, then replaces the library on successful parsing. Available before practice starts. |
| app.py · show_sources(ids, label), margin_note(label, text), reading_list(summary), learning_panel(ctl) | Render index-backed citations as `→ file, p. N` lines, a red-ruled margin note (answer note, explanation), the numbered review list with page/slide references (shared by Practice completion and Analytics), and the Practice side column (grading table and topic signals). valid_chunks(ids) returns the MaterialChunk records that exist in the index. |
| ui/components.py · html(markup), icon(name, size), desk_status(mode, ready, sample=False, files=None, detail=None), heading(title, subtitle, eyebrow=None), sheet_title(title, note=None) | Trusted markup, a stroke icon string, the desk toolbar status (ink dot, mode, optional file count, optional sample stamp; `detail` becomes its hover text, used for the strategy and model-call details that used to sit in a Session details expander), a page head (red § number, bold title, red-pen underline that draws itself, subtitle), and the heading ruled across each sheet. There is no page footer; the course name appears only in this README. Dynamic text interpolated into markup is escaped. |
| ui/components.py · stat_cards(items) | Renders (label, value, detail, symbol) tuples as one joined tally box, like the score table on an exam cover. symbol is accepted for compatibility and no longer drawn. |
| ui/components.py · marked_options(options, correct, selected) → str, verdict(is_correct, citation=None) → str | Return markup for a graded bubble sheet and the grader's handwritten note. Your answer has a filled graphite bubble. The answer key gets a red ring and ✓. A wrong choice is struck through in red with ✗. Screen readers get "your answer" and "answer key" labels. The verdict reads "✓ Correct" or "✗ See <first source citation>", with the .pdf/.pptx extension dropped to keep the margin note short. Both functions return strings so the cover's example sheet can reuse them. The ring is an inline SVG drawn with stroke-dashoffset. The strike is a red background line on an inline `.ink` span, so it follows wrapped lines. Per-mark delays are CSS variables (`--d-fill`, `--d-strike`, `--d-cross`, `--d-ring`, `--d-tick`), longer on the cover and quick on Practice. |
| ui/components.py · brand() → str | The masthead logo. The mark is a tilted mini bubble sheet with one filled answer and a red tick drawn across it. The wordmark is "Course" in regular weight and "Pilot" in bold on a highlighter swipe, with a mono "Practice exams from your slides" line underneath (hidden on phones). On load, the sheet drops in, the bubble fills, the tick draws and the highlighter swipes, in that order. |
| ui/components.py · pen_circle(text) → str, pen_miss(text, note='asked again') → str, sticky_note(text, title='Note'), teacher_comment(correct, answered, show_score=True) | Hand-drawn extras. pen_circle wraps words in a 5 px red loop that fully encloses them, closes with an overshoot, and draws on load (cover headline). pen_miss underlines a word with a red squiggle and writes a small handwritten margin note beside it (below it on phones); the cover slogan uses it on "miss". sticky_note renders a taped yellow note with one short tip in handwriting (Practice before the first answer, the upload page). teacher_comment writes the score and a handwritten comment in red: ≥80 % "Excellent work…", ≥50 % "Good effort…", otherwise "Let's go over these pages again." It is labelled "one session, not a grade" and appears on Practice completion and the Report card; the Report card passes show_score=False because its Score sheet already circles the fraction. |
| ui/components.py · accuracy_ring(attempts), attempt_trail(ctl), initial_progress(ctl) | Render the score as a red-pen circled fraction with no repeated text line (grey dashed circle before any answer), a grade table of the last 10 questions with red ✓/✗ marks, and a bubble row for the initial pass with the queue length. Names are unchanged for compatibility. |
| ui/components.py · topic_chart(ctl, topics=None), material_chart(chunks), activity_chart(activities), activity_timeline(activities) | Highlighter-stroke bars for per-topic correct counts and per-file usable pages. Topic status renders as a rubber stamp: needs practice → solid red, review recommended → dashed red, possibly mastered → blue, other → pencil grey. Plus a bordered action stack (explain blue, diagnose red, reinforce graphite, reassess yellow) and numbered lab entries. None of these renderers have callbacks. |
| ui/demo.py · create_demo(strategy) | Returns a session initialization dictionary backed by eval/fixture_course.json, ScriptedLLM and keyword retrieval. The fixed question bank can run out of follow-ups. |
| ui/research.py · agent_lab(ctl, snapshots), decision_trace(ctl, snapshots), comparison_chart(stats) | Accept an optional controller and question-ID-to-Feedback snapshot mapping. The page is titled "Lab notebook", and each tab renders inside a sheet (sheet_trace, sheet_compare, sheet_results). comparison_chart turns the per-strategy means into an Altair chart of grouped horizontal bars: Agent in blue ink, baseline in pencil grey, % axis, full metric names. Selectors change the event, report or scenario. Trace steps render as numbered entries (`data-step`), and Replay changes a UI revision to restart their animation. With no CSV under eval/results/, both the Strategy Comparison and Evaluation Results tabs show an empty-state message. |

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

The sections mapping in app.py defines navigation labels and section numbers (`view: (label, number)`). The number appears above each page title as `§ NN` (the section name is left to the active tab); the tab numbering comes from CSS. NAV_HELP adds hover text to a tab (currently Agent Lab). CSS targets Streamlit container keys: masthead, workspace_nav, nav_<view>, desk_tools, page_<view>_… (the page-turn wrapper), cover_copy, cover_actions, workspace_preferences (the Settings popover), new_session, sheet_* (any paper sheet: sheet_question, sheet_grades, sheet_topics, sheet_complete, sheet_resume, …), question_step_* (the per-question turn wrapper), topic_rows, score_* / marks_* / pass_* / topic_* (content-keyed grading blocks), question_text and document_page. lab_strip, sheet_topic_filter and sheet_library_overview were removed. When renaming these keys, update ui/styles.css together. The old panel_*, answer_right, answer_wrong and answer_correct keys no longer exist. The answer review is the marked_options markup.

### Visual system

The frontend is styled as a marked exam paper, because CoursePilot's job is practice, grading and tracing every answer back to a page. All tokens are declared once in the `:root` block of ui/styles.css.

| Element | Treatment | Tokens |
|---|---|---|
| Canvas | Off-white paper with a 24 px blue graph grid on a fixed `.stApp::before` layer. The grid has a 1.2 px Gaussian blur and a radial mask that fades it toward the centre. The content column is 84 % paper over the already-blurred grid, so text never sits on sharp grid lines. The column deliberately has no backdrop-filter or perspective, because either would trap the fixed desk toolbar inside it. The page-turn tilt uses perspective() inside its keyframes instead. A double red margin line runs down the column (hidden below 760 px). | `--paper`, `--grid`, `--margin` |
| Navigation | Folder-divider tabs (46 px, 16 px semibold labels) on a 2 px ink rule. Inactive tabs are manila and sit 5 px lower; hovering lifts them with a spring easing. The active tab grows to 54 px, turns paper-coloured, gets a red top edge and red number, and merges into the page below. | `--manila`, `--paper`, `--red` |
| Sheets | White paper with a thin rule and a one-sheet stack offset instead of rounded cards and shadows | `--sheet`, `--rule`, `--stack` |
| Ink colours | Black ink for text and primary buttons. Blue ink for links, references and hover. Red pen only for grading marks, stamps and section numbers. Yellow highlighter for evidence bars and the current section. | `--ink`, `--graphite`, `--pencil`, `--blue`, `--red`, `--hl` |
| Type | One family. IBM Plex Sans for all text: body 16 px, buttons and tabs semibold in sentence case, titles 700. IBM Plex Mono only for small labels, numbers and citations. Caveat only for the grader's pen (verdicts, ticks, scores, comments, sticky notes). The same families are set in `.streamlit/config.toml` (`font`, `headingFont`, `codeFont`), so native widgets (radio, slider, inputs, popovers, tables) match. | `--sans`, `--mono`, `--hand` |
| Motion | Opening sequence on the cover (about 3.4 s): grid and margin line fade and draw, the headline rises line by line, the red loop circles "your own", the example sheet drops in, then the bubble fills, the wrong option is struck and crossed, the key is ringed and ticked, the verdict is written and the next-step slip appears. The two-line slogan rises with the headline, "your slides" is highlighted, and "miss" is squiggled with an "↺ asked again" note as the example sheet is graded. Pages turn on navigation. | `@keyframes` in ui/styles.css |

### Frontend interface changes (exam-paper redesign, November 2026)

This revision changes presentation only. No backend module, data shape, session_state key or export format changed.

| Area | Before | After |
|---|---|---|
| Overview cover | Dark banner with a stock library photo and two entry cards | A Form CP-1 cover sheet (title, fact fields, numbered instructions, Upload materials / Try the sample), a tilted example question graded with marked_options and verdict, and an Agent Lab strip. ui/assets/library.jpg was deleted. |
| Navigation | Icon masks generated in app.py (`nav_masks`, `urllib.parse.quote`) | A CSS counter numbers the buttons. sections values are now (label, number) instead of (label, icon name). |
| Top of page | Section label, mode pill and a separate sample banner | exam_header(): course, numbered section and mode fields, plus a "Sample · not graded" stamp that replaces the banner. |
| Card containers | panel_* keys and the stat-card grid | sheet_* keys, sheet_title() headings and the joined stat_cards() tally box. |
| Live question | Rounded option cards with letter badges | The native st.radio styled as a bubble answer sheet. The submit button reads "Hand in answer". |
| Answer review | answer_right / answer_wrong / answer_correct containers | marked_options() with a red ring, ✓, strike-through and ✗, plus verdict() in the sheet corner and margin_note() for explanations. Next steps render as a dashed tear-off slip (`.next-slip`). |
| Session pulse | Accuracy ring, coloured trail cells, bar progress | A red circled score, a ruled grade table and bubble progress (same function names). |
| Topic status | Rounded colour chips (`.status`) | Rubber stamps (`.stamp.small` with `red`, `red soft`, `blue`). |
| Page titles | Practice complete, Learning analytics, Agent Lab | Practice complete, Report card, Lab notebook. Each has a `§ NN` number above it. |
| Navigation (follow-up) | A manila sidebar with a numbered contents list and a Preferences expander | No sidebar. A masthead with folder-divider tabs (`masthead`, `workspace_nav`), a Settings popover (`workspace_preferences`) and New session (`new_session`). A per-view `st.html` script centres the active tab when the strip scrolls. |
| exam_header signature | exam_header(number, section, mode, ready, sample=False) | exam_header(mode, ready, sample=False, files=None). The section now appears in the tabs and the page eyebrow, and the file count moved here from the sidebar. |
| Background | Sharp graph grid painted directly on `.stApp` | A blurred, centre-faded grid layer behind a frosted reading column. |
| Agent Lab | Tab content directly on the page, default Streamlit bar chart with truncated labels | Each tab in a sheet. comparison_chart() renders an Altair chart in the paper palette with full metric names. |
| Brand (follow-up) | Plain "CoursePilot" text with a ✓ glyph | brand(): a bubble-sheet logomark with a pen-drawn tick, a two-weight wordmark with a highlighter on "Pilot", and a course tagline. `.brand-mark`, `.brand-name`, `.brand-sub`. |
| Status and tools (follow-up) | The info strip under the tabs held the exam-header fields, Settings and New session | Removed from the page flow. desk_status() plus Settings and New session sit in the floating `desk_tools` toolbar (bottom-right; full width on phones, stamp hidden). exam_header() was replaced by desk_status(mode, ready, sample=False, files=None). |
| Cover details (follow-up) | Thin 3 px loop that did not reach around "your own"; Agent Lab text and link on different baselines | A thicker, larger, closed loop. The Agent Lab strip has a pen-coloured branch icon, and its text and link share one centre line (the markdown negative margin is cleared). |
| Typography (follow-up) | Archivo titles, uppercase mono buttons and tabs, Streamlit's default font in native widgets | IBM Plex Sans everywhere (theme `font`/`headingFont`), Plex Mono for labels (`codeFont`), Caveat for pen marks only. Buttons and tabs are sentence case. |
| Masthead layout (follow-up) | Settings and New session sat in the tab row and pushed the last tab out of view | The tab row holds only the brand and tabs. Settings and New session moved to the `info_strip` row with the exam-header fields. |
| Page transitions (follow-up) | Instant swap | `page_<view>_<variant>_<step>` wrapper replays a page-turn animation, and sheets cascade after it. app.py is split into page functions (page_cover, page_upload, page_desk, page_materials, page_practice, page_complete, page_analytics) called from render_page(). |
| Cover (follow-up) | Form header, fact fields, instructions and Agent Lab strip all competed for attention | One headline with a pen loop, a one-line lead, two buttons, a fine-print line, a self-marking example sheet with a paper clip, three handwritten-numbered steps and a one-line Agent Lab link. |
| Cover slogan (follow-up) | Three-sentence lead ("Upload your slides. Answer one question at a time. Every mark points back to the page…") that repeated the three steps below it | A two-line slogan, "Questions written from your slides. Follow-ups chosen by what you miss.", with a highlighter swipe on "your slides" and a red squiggle plus handwritten "↺ asked again" note on "miss" (pen_miss), timed to the example sheet's grading. |
| Redundancy pass (follow-up) | The same information appeared in several places: Agent Lab strip and tab, cover eyebrow and brand subtitle, a two-line fine print, a footer on every page, duplicated explanations and score lines, a Topics tab repeating the Performance chart, extra New session buttons | Cover: Agent Lab strip and eyebrow removed, fine print shortened to one line, columns 0.95 : 1 with a medium gap so the title sits closer to the example sheet. footer() removed (bottom padding still clears the floating toolbar). Page eyebrows show only `§ NN`; Materials is titled "Check your extraction". Practice: one answer note and one Sources expander, a single note before the first answer, no repeated score line, Session details moved to the desk-status hover text. Overview drops the library chart and tally. Materials' Upload tab no longer has its own New session button. Completion drops its tally. Analytics: Topics tab merged into Performance with an in-place filter; tally reads "N initial · M follow-up questions" and "Follow-up actions · chosen by …"; the score comment there omits the fraction. Agent Lab tabs use sentence case. |
| Practice transitions (follow-up) | Every question step remounted the whole page, so the grading table and topic signals slid in again on each Next question; handing in an answer used st.rerun, which also remounted everything | The page wrapper key no longer changes per step (`page_practice_desk_static` / `_done`); only the question sheet turns inside a `question_step_<n>_<ask|review>` wrapper. The grading column renders after the question in the same run and stays mounted: its cards animate only when they first appear. Inside them, the score circle (`score_<right>_<n>`), grade table (`marks_<n>`), initial-pass row (`pass_…`) and each topic row (`topic_<i>_<right>_<n>_<status>`) are keyed by their content, so a new mark redraws just the parts that changed, and only the newest ✓/✗ and bubble are written in. Hand in answer is now an on_click callback (`hand_in`) that sets `pending_answer`; page_practice marks it with the spinner in place, with no st.rerun. The scroll-to-top `st.html` is rendered on every run (empty when idle) so it no longer shifts element positions and remounts the page. |
| Cover spacing (follow-up) | Cover copy sat 32 px from the red margin line (the pen loop nearly touched it) with a 125 px gap before the example sheet | `--cover-indent` (clamp 16–44 px, 0 on phones) indents the cover copy and the three steps, leaving about 80 px before the sheet. Below 1150 px the "asked again" note sits under the squiggle so it never runs into the sheet; step descriptions use `text-wrap: pretty`. |
| Cover example sheet size (follow-up) | The example sheet was about 570 px wide with Practice-sized type, competing with the headline | Capped at 480 px and right-aligned with the same `--cover-indent` inset the cover copy has on the left, padding 20/22 px, question 18 px, options 15 px, verdict 27 px. Bubble size is unchanged so the answer-key ring stays centred; Practice is unaffected. |
| Handwriting (follow-up) | Verdict, ticks and score only | Also red-pen page-title underlines, sticky-note tips, a handwritten teacher comment, and pen-drawn rings and strikes. |
| Secondary menus (follow-up) | Settings popover and expanders in default Streamlit styling | Settings has sheet_title sections (Settings, Model) and a hard paper shadow. Expanders (sources, follow-up and session details) share one folded-note style. Session details moved inside the question sheet. |
| Theme config | Slate primary colour | Ink primary `#1b2130`, paper background `#fbfaf6`, light paper secondary `#f1efe8` (inputs no longer turn manila). `[client] toolbarMode = "minimal"` stays. |

### Research data and validation

Run `python eval/run_eval.py --no-embeddings` to create a labelled stub report under eval/results/. Run `python eval/run_eval.py --llm openai` with a configured key for model measurements. Each comparison uses one selected CSV and only scenario IDs having exactly one rule and one agent row. Each row records scenario, strategy, action, policy_used, reason, action_acceptable, action_preferred, weak_topics_exact, weak_topic_recall, citations_present, citations_on_topic, model_calls and seconds. New reports also include grading_correct, the run-wide deterministic grading check repeated for each row. Older reports omit that measurement. The results tab exposes raw rows. Latency measures one decision; weak-topic identification uses the shared state rule. Stub runs demonstrate the harness.

Run `python -m pytest -q` for backend regressions and `python -m compileall -q app.py ui coursepilot eval` for compilation. For an offline UI check, choose Try the sample, miss one question, inspect Agent Lab, return to Practice, finish the session and inspect Analytics. With long documents, optional embedding downloads and live generation may increase preparation time.

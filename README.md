# CoursePilot

A course-grounded adaptive practice assistant (EE P 500D final project, Xianzhe Li & Weitao Yan).

Students upload lecture PDFs/PPTX. CoursePilot extracts text with page or slide numbers, generates four-option multiple-choice questions with stored answer keys and sources, and grades them deterministically. **The research problem is what to do after a wrong answer.** The tool picks one follow-up: **explain**, **diagnose**, **reinforce** or **reassess**.

**The story in four lines** (full version, slide outline and demo script: [docs/STORY.md](docs/STORY.md)):
1. **Problem.** Wrong answers mean different things: a slip, a repeated miss, a plain mistake, or a *specific confusion* with a neighbouring concept. "Re-explain everything" fails the slips and the confusions.
2. **Where an agent is needed.** Counting what was already tried is a rule's job: a strong **History rule** baseline is exact there. Recognising a specific confusion needs reading the options and the course, and every count-based rule scores 0% on it.
3. **Design.** The **Hybrid Agent** (`HybridAgentPolicy`) works in four steps:
   - **counts** in code;
   - **proposes** a confusion (substitution and swap tests);
   - **verifies** the claim in an independent call, which also writes a contrast **probe** with a trap option;
   - **observes** the student's answer to confirm or rule the confusion out, and **remembers** it in a learner model and a class-wide cache.
4. **Evidence** (95% bootstrap intervals over tasks):
   - **Main test:** 228 tasks over 13 English courses, labelled unanimously by independent annotator agents (κ = 0.82).
   - **Right follow-up:** Hybrid 83% [79, 87], best baseline 64%; vs the History rule +33 pts [+26, +40].
   - **Confusions:** 77% caught with 11% false alarms; the single-call Agent raises 54% false alarms.
   - **Closed loop:** the learner model is right 85% [79, 91] of the time; rules and the pure-LLM tutor stay at 50%.
   - **Ablations:** each removed part breaks one capability.
   - **Cost:** cheapest per right decision (2,937 tokens vs 4,646 for a one-call pure-LLM tutor); with the class cache, each later student costs about 960 tokens vs 1,446.

   Details: [eval/reports/RESULTS.md](eval/reports/RESULTS.md).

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
streamlit run app.py                                   # the app (Agent Lab: decision trace, this session · 3 ways, cost)
python -m pytest -q                                    # offline tests (no API key needed)
python eval/harness.py                                 # offline dry run of the evaluation harness (stub LLM)
python scripts/smoke_session_replay.py <lecture.pdf>   # one real PDF → full session → three-way replay (needs a key)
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
| `coursepilot/replay.py` | Replays a finished session's wrong answers through several strategies (Agent Lab "This session · 3 ways") | shared |
| `eval/` | Evaluation: runners at the top (`harness.py`, `simulate_learners.py`, `class_sim.py`), `builders/`, `tasks/`, `fixtures/`, `annotation/`, `reports/` (index: [eval/README.md](eval/README.md)) | member 2 |
| `docs/` | `STORY.md`: problem → agent → evidence, slide outline, demo script | shared |
| `scripts/` | `smoke_session_replay.py`: one PDF → full session → three-way replay | shared |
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

Index of the folder: [eval/README.md](eval/README.md). All results, confidence intervals and caveats: [eval/reports/RESULTS.md](eval/reports/RESULTS.md).

**Strategies compared** (all see the same state and use the same fixed action set):
- **Rule-based baseline** (`RuleBasedPolicy`): always explain, then reinforce.
- **History rule** (`HistoryRulePolicy`): a strong non-agentic baseline; a state machine over the follow-ups already given and the right/wrong record. No model call, no reading of text.
- **Pure-LLM tutor** (`LLMTutorPolicy`): one large call per wrong answer decides and writes the explanation and the next question.
- **Single-call Agent** (`AgentPolicy`): one call picks the action with a fixed precedence.
- **Hybrid Agent** (`HybridAgentPolicy`, the app's "Agent"):
  1. counts in code;
  2. one call proposes a confusion from the question and options;
  3. one call verifies it against 2–3 slides and writes a contrast probe with a trap option;
  4. the student's answer to the probe confirms or rules out the confusion;
  5. a learner model and a (question, option) cache remember what was verified.
- Ablations: `hybrid_nocount`, `hybrid_noverify`, `hybrid_noprobe`, `hybrid_nomemory`.

**Task sets** (`eval/tasks/`, labels from the written rules in `eval/annotation.py`):
- **`tasks_heldout3.jsonl`**: the main test. 228 tasks over 13 English courses, built only from items that 3 independent annotators labelled unanimously (9 annotator agents in all, Fleiss' κ = 0.82). 114 confusions are paired with 114 plain mistakes.
- **`tasks.jsonl`**: 50 tasks on the CV course (repeated misses, follow-up cap, prompt injection, unanswerable questions). Its confusion labels come from an independent 3-annotator re-annotation (κ = 0.85).

```bash
python eval/harness.py --tasks eval/tasks/tasks_heldout3.jsonl --strategies rule,history,llm_tutor,agent,hybrid --llm openai --runs 2
python eval/harness.py --tasks eval/tasks/tasks.jsonl --strategies rule,history,llm_tutor,agent,hybrid,hybrid_nocount --llm openai --runs 2
python eval/simulate_learners.py --llm openai --limit 60          # closed loop: misconception vs slip learners, with ablations
python eval/class_sim.py --llm openai --n-tasks 30 --students 5   # class-scale tokens with the (question, option) cache
python eval/builders/build_cost_summary.py                        # eval/reports/cost_summary.json (with bootstrap CIs) for the Agent Lab
python eval/builders/aggregate_annotations.py                     # annotator agreement, consensus, held-out set 3, CV re-annotation
python eval/builders/build_tasks.py                               # regenerate tasks.jsonl from the scenarios and the CV consensus
python eval/annotation.py check                                   # the written rules reproduce the scenario labels
```

Task sets that were used during development (held-out sets 1 and 2, template sets on 14 courses, the 20-scenario runner) were retired; their history is summarised in RESULTS.md and kept in git history.

## Frontend Architecture and Interface Documentation

Run `streamlit run app.py` from the repository root after the Setup steps. The tested environment uses Python 3.11 and Streamlit 1.67. The Streamlit process calls the Python backend in memory. There is no separate backend server, frontend HTTP API, build step or frontend authentication service. The OpenAI key lives only on the server: set OPENAI_API_KEY in the environment or the ignored .env file. The UI never renders it, not even masked; it shows only whether a key is configured. Try the sample runs offline.

### Pages and navigation

| Section | Controls and scope |
|---|---|
| Overview | On first use, a cover with one headline, Upload materials / Try the sample, a graded example sheet that marks itself during the opening animation, and three skimmable steps. Agent Lab is reached from its tab (hover text explains it). Once material exists, the study desk shows the next step and the grade table. |
| Materials | Upload up to five PDF/PPTX files, inspect skipped pages and errors, select a file and page in Extraction Preview, inspect usable locations under Files, then start practice. To switch courses, use New session in the desk toolbar, which clears the current course. |
| Practice | Answer one queued question, inspect its stored key, explanation and sources, then continue to the generated follow-up or reassessment. The review shows one answer note (plus the materials explanation only when it differs) and one Sources expander. Before the first answer the right column is a single note. Completion shows the handwritten score comment, review references, Open analytics and a restart control. |
| Analytics | Inspect current-session score, topic outcomes (filterable in place), activity mix, and history filtered by topic. Download the JSON report. Unanswered topics have no evidence. |
| Agent Lab | Shows the **current session**. A new upload, a new practice session or the sample starts it empty. Tabs:<br>• **This session · 3 ways**: every wrong answer of this session is replayed, from the state at that moment, through the rule-based baseline, a pure LLM and the Agent. New wrong answers are compared automatically when the tab opens; a toggle switches this off, and answers already compared are not replayed again. It shows a tally per strategy, charts of model calls, retrieval searches, tokens and seconds per wrong answer, what each strategy would do, and the replay CSV. Each session's CSV is saved under `data/sessions/` (gitignored) and listed under *Earlier sessions*.<br>• **This session · cost**: live model calls, tokens and searches of the whole session (topic extraction and question generation included), with tokens per purpose.<br>• **Decision trace**: replay one recorded decision with its evidence and the guardrails that applied (a warning appears when slide text contained tag-like markup that was escaped).<br>• **Benchmark & safety**: the report card (task accuracy next to the baselines, pass^3, pass@3, turns, tokens, attack success, over-refusal, with how each is graded), one real failure, and the fixed evaluation summary (`eval/reports/cost_summary.json`), labelled as not this upload's data. |

There is no sidebar. A masthead at the top holds the brand and the five sections as folder-divider tabs. Low-priority status and tools are not in the page flow. A floating desk toolbar (key desk_tools, fixed to the bottom-right corner; a full-width bar on phones) shows the connection mode, the file count, a "Sample · not graded" stamp for offline sessions, the Settings popover and New session. The tab numbers (01–05) come from a CSS counter on the native Streamlit buttons, so the tabs stay keyboard accessible. On narrow screens the tabs scroll sideways on their own row, the active tab is scrolled into view, and Settings and New session become icon buttons. The responsive layout places each question before its grading table. The visual system is a marked exam paper (see "Visual system" below). Every page renders inside a container keyed by view (and, on Practice, by question step), so switching pages replays a short page-turn animation (fade, lift, slight tilt, blur-in, about 0.55 s), and sheets cascade in after it. CSS animations also draw the red-pen marks, highlighter fills and recorded trace steps. Marks are styled in their final state, and animations only supply the starting frame, so reduced-motion users (all animation disabled) still see every mark.

The Settings popover (key workspace_preferences) groups the follow-up strategy, initial question count (3–8), the server key status and the model. Strategy is stored under strategy and question count under initial_count. The model is a widget value passed to OpenAILLM when practice starts; the key is read server-side by OpenAILLM and never passes through a widget. The three controls are disabled while a controller exists, including after completion. New session clears the in-memory workspace and restores the initial configuration. The desk toolbar status shows one of Offline sample, API key configured or API key needed, plus the library's file count once materials exist. Configured indicates a nonempty server-side key, not a successful API connection check.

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
| ui/demo.py · create_demo(strategy) | Returns a session initialization dictionary backed by eval/fixtures/fixture_course.json, ScriptedLLM and keyword retrieval. The fixed question bank can run out of follow-ups. |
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

The Agent Lab reads two kinds of data. The first is the current session: decision snapshots, plus the three-way replay (`coursepilot/replay.py`), which makes model calls when you press its button. The second is `eval/reports/cost_summary.json`, built from the gitignored runs under eval/results/; the Evaluation runs tab lists those raw CSVs for inspection and download.

Run `python -m pytest -q` for backend regressions and `python -m compileall -q app.py ui coursepilot eval` for compilation. For an offline UI check, choose Try the sample, miss one question, inspect Agent Lab, return to Practice, finish the session and inspect Analytics. With long documents, optional embedding downloads and live generation may increase preparation time.

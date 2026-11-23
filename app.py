"""CoursePilot's Streamlit learning workspace. Backend logic lives in coursepilot/."""
from __future__ import annotations

import json
import tempfile
from copy import deepcopy
from html import escape
from pathlib import Path

import pandas as pd
import streamlit as st

from coursepilot.generation import extract_topics
from coursepilot.llm import DEFAULT_MODEL, LLMError, OpenAILLM, check_api_key, require_user_key, server_key_configured
from coursepilot.models import OPTION_LETTERS
from coursepilot.parsing import MAX_FILES, ParseError, parse_files
from coursepilot.policy import HistoryRulePolicy, HybridAgentPolicy, RuleBasedPolicy
from coursepilot.retrieval import RetrievalIndex
from coursepilot.workflow import QuizController
from ui.components import (html, brand, heading, sheet_title, desk_status, stat_cards, marked_options, verdict,
                           pen_circle, pen_miss, sticky_note, teacher_comment, accuracy_ring, attempt_trail, topic_chart,
                           initial_progress, material_chart, activity_chart, activity_timeline)
from ui.access import GRANTED, require_access_code
from ui.demo import create_demo
from ui.research import agent_lab

st.set_page_config(page_title="CoursePilot · Practice from your lectures", page_icon=":material/edit_note:", layout="wide")
st.markdown(f"<style>{(Path(__file__).parent / 'ui' / 'styles.css').read_text()}</style>", unsafe_allow_html=True)
require_access_code()   # no-op unless COURSEPILOT_ACCESS_CODE is set on the server
ss = st.session_state
USER_KEY = '_user_openai_key'   # a visitor's own key: this browser session only, server memory, never shown or saved
ss.setdefault('initial_count', 5)

# Navigate to the reading start only after an explicit page/answer transition.
# This script is static application code; no course content is interpolated. The element is rendered on every run
# (empty when not scrolling): adding it conditionally would shift every later element and remount the whole page.
SCROLL_TOP_JS = """requestAnimationFrame(() => {
    const main = document.querySelector('[data-testid="stMain"]');
    const behavior = matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth';
    if (main) main.scrollTo({top: 0, behavior});
    window.scrollTo({top: 0, behavior});
});"""
scroll_now = ss.pop('_scroll_to_top', False)
ss._scroll_seq = ss.get('_scroll_seq', 0) + int(scroll_now)
st.html(f'<script data-seq="{ss._scroll_seq}">{SCROLL_TOP_JS if scroll_now else ""}</script>', unsafe_allow_javascript=True)


# ---- Callbacks ---------------------------------------------------------------

def make_policy(strategy, llm):
    if strategy == 'Agent':
        return HybridAgentPolicy(llm)
    return HistoryRulePolicy() if strategy == 'History rule' else RuleBasedPolicy()


def navigate(view):
    ss.workspace_view = view
    ss._scroll_to_top = True


SESSION_KEYS = ('snapshots', 'three_ways', 'feedback', 'pending_answer', 'session_id')


def clear_session_data():
    """A new upload, a new practice session or the sample starts with an empty Agent Lab."""
    for key in SESSION_KEYS:
        ss.pop(key, None)


def reset_session():
    for key in list(ss):
        if key not in (GRANTED, USER_KEY):   # a new practice session keeps the access code and the visitor's key
            del ss[key]
    ss._scroll_to_top = True


def key_ready():
    """Is there a key this session may use: the visitor's own, or the server's when the server allows it?"""
    return bool(ss.get(USER_KEY)) or (server_key_configured() and not require_user_key())


def forget_user_key():
    ss.pop(USER_KEY, None)


def api_key_settings(active):
    """Settings › Model: let a visitor use their own OpenAI key. The server's key is never sent to the page."""
    if ss.get(USER_KEY):
        st.caption('OpenAI API key: **your own key** · kept for this browser session only, never saved or shown.')
        st.button('Forget my key', icon=':material/key_off:', on_click=forget_user_key, disabled=active,
                  help='Locked during practice. Start a new session first.' if active else None)
        return
    if require_user_key():
        st.caption('This deployment needs your own OpenAI API key.')
    elif server_key_configured():
        st.caption('OpenAI API key: the server\'s key is used. You can use your own instead.')
    else:
        st.caption('No OpenAI API key on the server. Enter your own to generate questions.')
    with st.form('user_api_key', clear_on_submit=True, border=False):
        st.text_input('Your OpenAI API key', type='password', placeholder='sk-…', disabled=active, key='_user_key_input',
                      help='Used only for this browser session: kept in server memory, never written to disk, '
                           'logs or reports, and never sent back to the page.')
        st.form_submit_button('Use my key', disabled=active, on_click=submit_user_key)
    if ss.get('_user_key_error'):
        st.error(ss.pop('_user_key_error'))


def submit_user_key():
    """Validate the entered key, keep it server-side, and wipe the input widget's state either way."""
    entered = (ss.get('_user_key_input') or '').strip()
    ss['_user_key_input'] = ''
    if not entered:
        return
    problem = check_api_key(entered)
    if problem:
        ss['_user_key_error'] = problem
    else:
        ss[USER_KEY] = entered


def continue_practice():
    ss.feedback = None
    ss._scroll_to_top = True
    ss.workspace_view = 'practice'


def hand_in(question_id):
    """Record the answer to mark; page_practice marks it during this run."""
    ss.pending_answer = question_id
    ss._scroll_to_top = True


def sample_session():
    clear_session_data()
    ss.update(create_demo(ss.get('strategy', 'Agent')))
    ss.initial_count = 3
    ss._scroll_to_top = True


# ---- Shared pieces -----------------------------------------------------------

def valid_chunks(ids):
    return [ss.index.by_id[c] for c in dict.fromkeys(ids) if 'index' in ss and c in ss.index.by_id]


def show_sources(ids, label="Sources"):
    valid = valid_chunks(ids)
    if not valid:
        return
    with st.expander(f"{label} · {len(valid)}"):
        for c in valid:
            html(f'<div class="source-ref">→ {escape(c.citation)}</div>')
            st.write(c.text)


def margin_note(label, text):
    html(f'<div class="margin-note"><span>{escape(label)}</span><p>{escape(text)}</p></div>')


def reading_list(summary):
    if not summary['review_topics']:
        st.write('No topics are currently flagged for review.')
        return
    rows = []
    for topic in summary['review_topics']:
        refs = ' · '.join(escape(r) for r in summary['review_sources'].get(topic, []))
        rows.append(f'<li><strong>{escape(topic)}</strong>' + (f'<span>{refs}</span>' if refs else '') + '</li>')
    html('<ol class="reading-list">' + ''.join(rows) + '</ol>')


def misconception_list(ctl):
    """The Agent's learner model: which confusions it suspects, has confirmed by a test, or has ruled out."""
    items = ctl.state.misconceptions
    if not items:
        return False
    icon = {'confirmed': 'Confirmed by your answer', 'suspected': 'Suspected, being tested', 'resolved': 'Ruled out'}
    rows = [f'<li><strong>{escape(m["topic"])}</strong> ↔ {escape(m["confused_with"])}'
            f'<span>{icon.get(m["status"], m["status"])} · seen {m["times_seen"]}×</span></li>' for m in items]
    html('<ol class="reading-list">' + ''.join(rows) + '</ol>')
    return True


def learning_panel(ctl):
    if not ctl.state.attempts:
        # Before the first answer there is nothing to grade: one note instead of empty tables.
        sticky_note(f'{sum(q.purpose == "initial" for q in ctl.state.questions.values())} questions to start. Fill in one bubble, then hand it in. '
                    'Your marks and topic signals appear here.')
        return
    with st.container(key='sheet_grades'):
        sheet_title('Grading table', 'this session')
        accuracy_ring(ctl.state.attempts)
        attempt_trail(ctl)
        initial_progress(ctl)
    with st.container(key='sheet_topics'):
        sheet_title('Topic signals')
        topic_chart(ctl)
    if ctl.state.misconceptions:
        with st.container(key='sheet_misconceptions'):
            sheet_title('What the Agent thinks you mix up', 'learner model')
            misconception_list(ctl)


def upload_materials():
    files = st.file_uploader('Lecture files', type=['pdf', 'pptx'], accept_multiple_files=True, label_visibility='collapsed')
    st.caption(f'PDF & PPTX · up to {MAX_FILES} files · selectable text works best')
    if st.button('Build course library', icon=':material/arrow_forward:', type='primary', disabled=not files, width='stretch'):
        names = [f.name for f in files]
        if len(set(names)) != len(names):
            st.error('Give each lecture a unique filename so citations can distinguish them.')
        elif any(not f.size or Path(f.name).suffix.lower() not in {'.pdf', '.pptx'} for f in files):
            st.error('Choose nonempty PDF or PPTX files.')
        elif len(files) > MAX_FILES:
            st.error(f'Please upload at most {MAX_FILES} files.')
        else:
            with st.status('Reading your materials…', expanded=True) as status, tempfile.TemporaryDirectory() as tmp:
                paths = []
                for i, f in enumerate(files):
                    folder = Path(tmp) / str(i)
                    folder.mkdir()
                    p = folder / Path(f.name).name
                    p.write_bytes(f.getbuffer())
                    paths.append(p)
                try:
                    rep = parse_files(paths, [f.name for f in files])
                except ParseError as e:
                    status.update(label='Could not read the materials', state='error')
                    st.error(str(e))
                    st.stop()
                if rep.chunks:
                    clear_session_data()
                    ss.pop('controller', None)
                    ss.update(chunks=rep.chunks, report=rep, workspace_view='materials', _scroll_to_top=True)
                    status.update(label='Course library ready', state='complete')
                    st.rerun()
                for name, msg in rep.errors.items():
                    st.error(f'{name}: {msg}')
                status.update(label='No usable text found', state='error')
                st.warning('Try a PDF with selectable text or slides containing text.')


# ---- Masthead ----------------------------------------------------------------

has_materials = 'chunks' in ss
active = 'controller' in ss
finished = active and ss.controller.finished

# Section numbers label the folder tabs and the page eyebrows.
sections = {
    'overview': ('Overview', '01'),
    'materials': ('Materials', '02'),
    'practice': ('Practice', '03'),
    'review': ('Analytics', '04'),
    'lab': ('Agent Lab', '05'),
}
STRATEGY_NAMES = {'hybrid': 'Agent', 'agent': 'Agent (single call)', 'history': 'History rule', 'rule': 'Rule-based baseline'}
NAV_HELP = {'lab': 'Compare the Agent with the rule-based baseline and replay each decision.'}
view = ss.get('workspace_view', 'overview')
if view not in sections:
    view = 'overview'

with st.container(key='masthead', horizontal=True, vertical_alignment='bottom', gap='medium', wrap=True):
    st.markdown(brand(), unsafe_allow_html=True, width='content')
    with st.container(key='workspace_nav', horizontal=True, vertical_alignment='bottom', gap=None, wrap=False):
        for dest, (label, _) in sections.items():
            st.button(label, key=f'nav_{dest}', type='primary' if dest == view else 'secondary',
                      on_click=navigate, args=(dest,), help=NAV_HELP.get(dest))

# Keep the current tab visible when the tab strip scrolls sideways on narrow screens.
# Static application code; the view name only changes the markup so Streamlit re-runs it after navigation.
st.html(f"""<script data-view="{view}">
setTimeout(() => {{
    const nav = document.querySelector('.st-key-workspace_nav');
    const tab = nav && nav.querySelector('.st-key-nav_{view} button');
    if (!tab) return;
    const t = tab.getBoundingClientRect(), n = nav.getBoundingClientRect();
    nav.scrollLeft += t.left - n.left - (n.width - t.width) / 2;
}}, 120);
</script>""", unsafe_allow_javascript=True)

# Desk toolbar: low-priority status and tools, pinned to the bottom-right corner by CSS so they never take page space.
with st.container(key='desk_tools', horizontal=True, vertical_alignment='center', gap='small', width='content'):
    info = st.empty()
    with st.popover('Settings', icon=':material/tune:', key='workspace_preferences'):
        sheet_title('Settings', 'locked during practice' if active else 'used when practice starts')
        strategy = st.radio('Follow-up strategy', ['Agent', 'History rule', 'Rule-based baseline'], key='strategy',
                            disabled=active,
                            help='Agent: the history decides repeated misses; the model reads your wrong answer for a '
                                 'specific confusion and a second check verifies it. History rule: counts only. '
                                 'Baseline: always explains, then reinforces.')
        n_initial = st.slider('Initial questions', 3, 8, key='initial_count', disabled=active)
        st.caption('Extra questions may follow a missed answer.')
        sheet_title('Model')
        # The server's key stays on the server (environment or .env) and is never rendered, even masked: a
        # password widget ships its value to the browser. A visitor may enter their own key instead (empty field).
        api_key_settings(active)
        model = st.text_input('Model', value=DEFAULT_MODEL, disabled=active)
        st.caption('Question generation uses ' + ('your API account.' if ss.get(USER_KEY) else 'the server\'s API account.')
                   + ' Grading never calls a model.')
    if has_materials:
        st.button('New session', icon=':material/add:', on_click=reset_session, key='new_session',
                  help='Clears this session. Download your report first to keep it.')

mode = ('Offline sample' if ss.get('demo') else 'Your API key' if ss.get(USER_KEY)
        else 'API key configured' if key_ready() else 'API key needed')
label, number = sections[view]
with info:
    session_detail = None
    if active:
        session_detail = f"Strategy: {STRATEGY_NAMES.get(ss.controller.policy.name, ss.controller.policy.name)} · " + (
            'scripted responses, no API calls' if ss.get('demo') else
            f'model calls: {ss.controller.llm.meter.calls} · model time: {ss.controller.llm.meter.seconds:.1f}s')
    desk_status(mode, bool(key_ready() or ss.get('demo')), sample=bool(ss.get('demo')),
                files=len({c.file_name for c in ss.chunks}) if has_materials else None, detail=session_detail)


# ---- Pages -------------------------------------------------------------------

def page_cover():
    """First visit: one headline, one action, one example. Everything else is skimmable."""
    left, right = st.columns([0.95, 1], gap='medium', vertical_alignment='center')
    with left, st.container(key='cover_copy'):
        html('<h1 class="cover-title"><span class="line">Practice from</span>'
             f'<span class="line">{pen_circle("your own")}</span><span class="line">lectures.</span></h1>'
             '<p class="cover-lead"><span class="lead-line">Questions written from <mark class="hl">your slides</mark>.</span>'
             f'<span class="lead-line">Follow-ups chosen by what you {pen_miss("miss")}.</span></p>')
        with st.container(key='cover_actions', horizontal=True, gap='small'):
            st.button('Upload materials', type='primary', icon=':material/upload_file:', on_click=navigate, args=('materials',))
            st.button('Try the sample', icon=':material/play_arrow:', on_click=sample_session)
        html(f'<p class="cover-fine">PDF or PPTX · up to {MAX_FILES} files · graded by answer key, not a model</p>')
    with right:
        specimen = marked_options(['Convergence becomes very slow', 'The updates overshoot and diverge',
                                   'The gradient becomes zero', 'Step size does not matter'], 'B', 'A')
        html('<div class="specimen" aria-label="Example of a graded question"><span class="clip" aria-hidden="true"></span>'
             '<div class="q-head"><span class="q-no">No. 02</span><span class="q-tag">Initial</span><span class="q-topic">Gradient descent</span>'
             f'{verdict(False, "lec1 p.4")}</div>'
             '<p class="specimen-q">What happens when the learning rate is too large?</p>'
             f'{specimen}<div class="next-slip"><span>Next →</span><strong>Explain, then reinforce</strong></div></div>')
    html('<ol class="how-steps">'
         '<li><b>1</b><strong>Hand in your lectures</strong><span>Text is kept with its page or slide number.</span></li>'
         '<li><b>2</b><strong>Answer on the bubble sheet</strong><span>A miss triggers one follow-up chosen for you.</span></li>'
         '<li><b>3</b><strong>Read the marked paper</strong><span>Each mark links to the page to reread.</span></li></ol>')


def page_upload():
    heading('Hand in your materials', 'Upload up to five lecture files. CoursePilot keeps the page or slide number of every excerpt.', '§ 02')
    left, right = st.columns([1.8, 1], gap='large')
    with left, st.container(key='sheet_upload'):
        upload_materials()
    with right:
        sticky_note('Slides with real text work best. Scanned images have nothing to read.')


def page_desk():
    ctl = ss.controller if active else None
    heading('Your study desk', 'Pick up where you left off. Your files live under Materials.', '§ 01')
    with st.container(key='sheet_resume'):
        sheet_title('Next step')
        st.write('Your session review is ready.' if finished else 'Continue where you left off.' if active else 'Your materials are ready. Check the extraction, then generate questions.')
        st.button('View session review' if finished else 'Continue practice' if active else 'Prepare practice',
                  type='primary', on_click=navigate, args=('review' if finished else 'practice' if active else 'materials',), width='stretch')
        if ctl:
            attempt_trail(ctl)


def start_practice():
    if not key_ready():
        st.error('Add your OpenAI API key in Settings (bottom right) first.')
        return
    if not model.strip():
        st.error('Add a model name in Settings.')
        return
    try:
        with st.status('Preparing your practice…', expanded=True) as status:
            st.write('01 · Connecting your course material')
            llm = OpenAILLM(model=model.strip(), api_key=ss.get(USER_KEY))   # visitor's key, else the server's
            index = RetrievalIndex(ss.chunks)
            st.write('02 · Finding course topics')
            topics = extract_topics(ss.chunks, llm)
            st.write('03 · Creating source-linked questions')
            policy = make_policy(strategy, llm)
            ctl = QuizController(index, topics, llm, policy, n_initial=n_initial)
            if not ctl.start():
                status.update(label='No supported questions generated', state='error')
                st.error('Try materials with more explanatory text, or check your model configuration.')
                st.stop()
            clear_session_data()
            ss.update(index=index, topics=topics, controller=ctl, feedback=None, workspace_view='practice', _scroll_to_top=True)
            status.update(label='Practice ready', state='complete')
    except LLMError as e:
        st.error(str(e))
        st.stop()
    st.rerun()


def page_materials():
    heading('Check your extraction', 'See what was read from each file before generating questions.', '§ 02')
    rep = ss.report
    stat_cards([
        ('Source files', len({c.file_name for c in ss.chunks}), 'PDF and presentation files', 'file'),
        ('Readable pages', len({(c.file_name, c.page_or_slide) for c in ss.chunks}), 'pages / slides with text', 'book'),
        ('Excerpts', len(ss.chunks), 'source-linked chunks', 'chart'),
    ])
    left, right = st.columns([1.8, 1], gap='large')
    with left, st.container(key='sheet_library'):
        reader, coverage, upload = st.tabs(['Extraction preview', 'Files', 'Upload'])
        with upload:
            if active:
                st.caption('To study a different set of materials, use New session in the bottom-right toolbar.')
            else:
                st.caption('A successful upload replaces the current library.')
                upload_materials()
        with reader:
            names = list(dict.fromkeys(c.file_name for c in ss.chunks))
            selected = st.selectbox('Source file', names)
            selected_chunks = [c for c in ss.chunks if c.file_name == selected]
            locations = list(dict.fromkeys(c.page_or_slide for c in selected_chunks))
            location = st.pills('Page / slide', locations, default=locations[0], key=f'page_{selected}')
            location = location if location is not None else locations[0]
            with st.container(key='document_page'):
                html(f'<div class="document-heading"><span>{escape(selected)}</span><strong>p. {location}</strong></div>')
                for chunk in selected_chunks:
                    if chunk.page_or_slide == location:
                        st.write(chunk.text)
                html(f'<div class="page-folio">— {location} —</div>')
        with coverage:
            material_chart(ss.chunks)
    with right, st.container(key='sheet_plan'):
        sheet_title('Practice plan')
        if active:
            st.write('Your session is already prepared.')
            st.caption('Reading your library keeps your practice and answers intact.')
            st.button('Back to practice' if not finished else 'Open session review', type='primary', on_click=navigate,
                      args=('practice' if not finished else 'review',), width='stretch')
        else:
            html(f'<div class="plan-count">{n_initial}<span>initial questions · {escape(strategy)}</span></div>')
            st.caption('Follow-ups are added when a concept needs more practice.')
            if st.button('Start practice', icon=':material/arrow_forward:', type='primary', width='stretch'):
                start_practice()
            st.caption('Uses your API account to generate questions.')
    for name, pages in rep.skipped.items():
        st.warning(f'{name}: {len(pages)} page(s)/slide(s) had no usable text. Skipped: {pages[:15]}')
    for name, msg in rep.errors.items():
        st.error(f'{name}: {msg}')


def page_not_started():
    heading(label, 'Start a practice session to see questions and learning evidence here.', f'§ {number}')
    st.button('Open materials', type='primary', on_click=navigate, args=('materials',))


def page_complete(ctl, summary):
    heading('Practice complete.', 'Your paper is marked. Here is what to reread.', '§ 03')
    left, right = st.columns([1.6, 1], gap='large')
    with left, st.container(key='sheet_complete'):
        sheet_title('Suggested reading', 'from this session')
        reading_list(summary)
        if ctl.state.misconceptions:
            sheet_title('Concepts you tend to mix up', 'tested by the Agent')
            misconception_list(ctl)
    with right:
        teacher_comment(summary['correct'], summary['questions_answered'])
    first, second = st.columns(2)
    first.button('Open analytics', type='primary', icon=':material/insights:', on_click=navigate, args=('review',), width='stretch')
    second.button('Start another session', icon=':material/restart_alt:', on_click=reset_session, width='stretch')


def page_practice(ctl, summary):
    fb = ss.get('feedback')
    if ctl.finished and not fb:
        page_complete(ctl, summary)
        return
    left, right = st.columns([1.75, 1], gap='large')
    # The left column is filled first so a handed-in answer is marked in this same run (spinner in place, no
    # st.rerun). st.rerun would remount the whole page, replaying the grading column's entrance animations.
    pending = ss.pop('pending_answer', None)
    if pending and not fb and pending == ctl.current().question_id:
        with left, st.spinner('Marking your answer and preparing the next step…'):
            fb = ss.feedback = ctl.answer(ss.get(f'radio_{pending}'))
            ss.setdefault('snapshots', {})[pending] = deepcopy(fb)
    # Only the question sheet turns per step; the grading column stays mounted, so its cards do not replay.
    step = f"{len(ctl.state.attempts)}_{'review' if fb else 'ask'}"
    with left, st.container(key=f'question_step_{step}'), st.container(key='sheet_question'):
        if fb:
            q, attempt = fb.question, fb.attempt
            sources = valid_chunks(q.source_chunk_ids)
            html(f'<div class="q-head"><span class="q-no">No. {len(ctl.state.attempts):02d}</span>'
                 f'<span class="q-tag">{escape(q.purpose)}</span><span class="q-topic">{escape(q.topic)}</span>'
                 f'{verdict(attempt.is_correct, sources[0].citation if sources else None)}</div>')
            with st.container(key='question_text'):
                st.markdown(q.prompt)
            html(marked_options(q.options, q.correct_option, attempt.selected_option))
            expl = fb.explanation
            if expl and not expl['supported']:
                st.warning('Your materials do not provide enough evidence to support this explanation.')
            margin_note('Answer note', q.explanation)
            # Show the materials explanation only when it adds something beyond the answer note.
            if expl and expl['explanation'].strip() and expl['explanation'].strip() != q.explanation.strip():
                margin_note('From your materials', expl['explanation'])
            show_sources(list(q.source_chunk_ids) + list(expl['source_chunk_ids'] if expl else []))
            if fb.decision:
                html(f'<div class="next-slip"><span>Next →</span><strong>{escape(fb.decision.action.capitalize())}</strong>'
                     f'<p>{escape(fb.decision.reason)}</p></div>')
                d = fb.decision
                if d.decided_by == 'hypothesis confirmed':
                    margin_note('Confirmed', f'You picked the {d.confused_with} answer again on a question built to tell '
                                'the two apart. The explanation now contrasts them directly.')
                elif d.confused_with:
                    margin_note('What your answer suggests',
                                f'The option you chose is the right answer for {d.confused_with}, not for what was asked. '
                                'The next question asks you to tell the two apart.')
                with st.expander('Why this follow-up'):
                    st.write(f'Strategy: {STRATEGY_NAMES.get(d.policy.split("→")[0], d.policy)}'
                             + (f' · decided by: {d.decided_by}' if d.decided_by else '')
                             + f' · model calls to decide: {d.model_calls}')
                    show_sources(d.source_chunk_ids, 'Decision sources')
            for note in fb.notes:
                if ss.get('demo') and 'Could not generate a supported follow-up' in note:
                    note = 'This sample has no more follow-up questions for this concept. Continue with the next topic.'
                st.caption(note)
            st.button('View session review' if ctl.finished else 'Next question', icon=':material/arrow_forward:',
                      type='primary', on_click=continue_practice, width='stretch')
        else:
            q = ctl.current()
            html(f'<div class="q-head"><span class="q-no">No. {len(ctl.state.attempts) + 1:02d}</span>'
                 f'<span class="q-tag">{escape(q.purpose)}</span><span class="q-topic">{escape(q.topic)}</span>'
                 + (f'<span class="q-tag">tests: {escape(q.topic)} vs. {escape(q.probes)}</span>' if q.probes else '')
                 + '</div>')
            with st.container(key='question_text'):
                st.markdown(q.prompt)
            if q.flagged:
                st.warning(f'Question flagged for review: {q.flag_reason}')
            st.radio('Choose one answer', OPTION_LETTERS,
                     format_func=lambda letter: q.options[OPTION_LETTERS.index(letter)],
                     index=None, key=f'radio_{q.question_id}', label_visibility='collapsed', width='stretch')
            choice = ss.get(f'radio_{q.question_id}')
            st.button('Hand in answer', key=f'submit_{q.question_id}', icon=':material/check:', type='primary',
                      disabled=choice is None, width='stretch', on_click=hand_in, args=(q.question_id,))
            show_sources(q.source_chunk_ids)
    with right:
        learning_panel(ctl)


def page_analytics(ctl, summary):
    followup = sum(a.purpose != 'initial' for a in ctl.state.attempts)
    initial = summary['questions_answered'] - followup
    heading('Report card', 'Evidence from this session only. Use it to decide what to reread next.', '§ 04')
    stat_cards([
        ('Answered', summary['questions_answered'], f"{initial} initial · {followup} follow-up question{'s' if followup != 1 else ''}", 'target'),
        ('Topics', len(ctl.state.topics), f"{len(summary['review_topics'])} suggested for review", 'book'),
        ('Follow-up actions', len(summary['activities']), f'chosen by {STRATEGY_NAMES.get(ctl.policy.name, ctl.policy.name)}', 'branch'),
    ])
    insights, answers, journey = st.tabs(['Performance', 'History', 'Follow-up journey'])
    with insights:
        left, right = st.columns([1.5, 1], gap='large')
        with left:
            with st.container(key='sheet_topic_review'):
                sheet_title('Performance by topic')
                selected_topics = st.multiselect('Filter topics', list(ctl.state.topics), placeholder='All topics',
                                                 label_visibility='collapsed')
                topic_chart(ctl, selected_topics)
            with st.container(key='sheet_review'):
                sheet_title('Your next reading list')
                reading_list(summary)
                st.caption('One session is limited evidence. Keep practicing to strengthen these signals.')
        with right:
            with st.container(key='sheet_accuracy'):
                sheet_title('Score')
                accuracy_ring(ctl.state.attempts)
                attempt_trail(ctl)
            teacher_comment(summary['correct'], summary['questions_answered'], show_score=False)
            with st.container(key='sheet_activity'):
                sheet_title('Follow-up mix')
                activity_chart(summary['activities'])
    with answers, st.container(key='sheet_history'):
        rows = [{'#': i, 'Topic': a.topic, 'Question': ctl.state.questions[a.question_id].prompt,
                 'Purpose': a.purpose, 'Your answer': a.selected_option, 'Correct key': a.correct_option,
                 'Result': 'Correct' if a.is_correct else 'Missed'} for i, a in enumerate(ctl.state.attempts, 1)]
        if rows:
            table = pd.DataFrame(rows)
            chosen = st.multiselect('Filter history by topic', list(ctl.state.topics))
            if chosen:
                table = table[table.Topic.isin(chosen)]
            st.dataframe(table, hide_index=True, width='stretch')
        else:
            st.info('No answers have been recorded yet.')
    with journey, st.container(key='sheet_journey'):
        if summary['activities']:
            activity_timeline(summary['activities'])
        else:
            st.write('No follow-up activities were needed.')
    st.download_button('Download session report',
                       json.dumps({'summary': summary, 'state': ctl.state.export_dict(), 'mode': 'sample' if ss.get('demo') else 'live'}, indent=2),
                       file_name='coursepilot_session.json', mime='application/json', icon=':material/download:')


def render_page():
    if view == 'lab':
        agent_lab(ss.get('controller'), ss.get('snapshots', {}))
    elif view == 'overview':
        if has_materials:
            page_desk()
        else:
            page_cover()
    elif view == 'materials':
        if has_materials:
            page_materials()
        else:
            page_upload()
    elif not active:
        page_not_started()
    else:
        # Plain statements only: Streamlit "magic" would print the value of a bare expression.
        ctl: QuizController = ss.controller
        summary = ctl.summary()
        if view == 'practice':
            page_practice(ctl, summary)
        else:
            page_analytics(ctl, summary)


# A fresh container key per page replays the page-turn animation. During practice the key only changes when the
# session finishes; individual questions turn inside page_practice so the grading column stays put.
step = 'done' if active and view == 'practice' and ss.controller.finished and not ss.get('feedback') else 'static'
with st.container(key=f'page_{view}_{"desk" if has_materials else "cover"}_{step}'):
    render_page()

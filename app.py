"""CoursePilot's Streamlit learning workspace. Backend logic lives in coursepilot/."""
from __future__ import annotations

from copy import deepcopy
from ui.research import agent_lab
import json
import os
import tempfile
from pathlib import Path
from html import escape
from urllib.parse import quote

import pandas as pd
import streamlit as st

from coursepilot.generation import extract_topics
from coursepilot.llm import DEFAULT_MODEL, LLMError, OpenAILLM
from coursepilot.models import OPTION_LETTERS
from coursepilot.parsing import MAX_FILES, ParseError, parse_files
from coursepilot.policy import AgentPolicy, RuleBasedPolicy
from coursepilot.retrieval import RetrievalIndex
from coursepilot.workflow import QuizController
from ui.components import (html, icon, heading, stat_cards, process_map, accuracy_ring,
                           attempt_trail, topic_chart, initial_progress, material_chart,
                           activity_chart, activity_timeline)
from ui.demo import create_demo

st.set_page_config(page_title="CoursePilot · Study workspace", page_icon=":material/menu_book:", layout="wide")
st.markdown(f"<style>{(Path(__file__).parent / 'ui' / 'styles.css').read_text()}</style>", unsafe_allow_html=True)
ss = st.session_state
ss.setdefault('initial_count', 5)

# Navigate to the reading start only after an explicit page/answer transition.
# This script is static application code; no course content is interpolated.
if ss.pop('_scroll_to_top', False):
    st.html("""<script>
    requestAnimationFrame(() => {
        const main = document.querySelector('[data-testid="stMain"]');
        const behavior = matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth';
        if (main) main.scrollTo({top: 0, behavior});
        window.scrollTo({top: 0, behavior});
    });
    </script>""", unsafe_allow_javascript=True)


def navigate(view):
    ss.workspace_view = view
    ss._scroll_to_top = True


def reset_session():
    for key in list(ss):
        del ss[key]
    ss._scroll_to_top = True


def continue_practice():
    ss.feedback = None
    ss._scroll_to_top = True
    ss.workspace_view = 'practice'


def sample_session():
    ss.update(create_demo(ss.get('strategy', 'Agent')))
    ss.initial_count = 3
    ss._scroll_to_top = True


def show_sources(ids, label="Course sources"):
    valid = [ss.index.by_id[c] for c in dict.fromkeys(ids) if 'index' in ss and c in ss.index.by_id]
    if not valid:
        return
    with st.expander(f"{label} · {len(valid)}"):
        for c in valid:
            html(f'<div class="source-ref">{icon("file", 17)}{escape(c.citation)}</div>')
            st.write(c.text)


def footer():
    html('<div class="footer"><span>CoursePilot <span class="footer-sep">/</span> EE P 500D</span>'
         '<span>Course-grounded practice. Session-based insights.</span></div>')


def learning_panel(ctl):
    with st.container(border=True, key='panel_pulse'):
        html(f'<div class="panel-title">{icon("chart")}<h3>Session pulse</h3></div>')
        accuracy_ring(ctl.state.attempts)
        initial_progress(ctl)
        st.divider()
        st.markdown('**Answer history**')
        attempt_trail(ctl)
    with st.container(border=True, key='panel_topic_map'):
        html(f'<div class="panel-title">{icon("target")}<h3>Topic signals</h3></div>')
        topic_chart(ctl)


def upload_materials():
    files = st.file_uploader('Lecture files', type=['pdf', 'pptx'], accept_multiple_files=True, label_visibility='collapsed')
    st.caption(f'PDF & PPTX · Up to {MAX_FILES} files · Selectable text works best')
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
                    ss.update(chunks=rep.chunks, report=rep, workspace_view='materials', _scroll_to_top=True)
                    status.update(label='Course library ready', state='complete')
                    st.rerun()
                for name, msg in rep.errors.items():
                    st.error(f'{name}: {msg}')
                status.update(label='No usable text found', state='error')
                st.warning('Try a PDF with selectable text or slides containing text.')


has_materials = 'chunks' in ss
active = 'controller' in ss
finished = active and ss.controller.finished
view = ss.get('workspace_view', 'overview')
if view not in ('overview', 'materials', 'practice', 'review', 'lab'):
    view = 'overview'

sections = {
    'overview': ('Overview', 'desk'),
    'materials': ('Materials', 'book'),
    'practice': ('Practice', 'target'),
    'review': ('Analytics', 'chart'),
    'lab': ('Agent Lab', 'branch'),
}
# Reuse the diagram icons in native, keyboard-accessible navigation buttons.
nav_masks = ''.join(
    f'.st-key-nav_{dest} {{ --nav-icon: url("data:image/svg+xml,{quote(icon(symbol), safe="")}"); }}'
    for dest, (_, symbol) in sections.items()
)
html(f'<style>{nav_masks}</style>')
with st.sidebar:
    html(f'<div class="brand"><span class="brand-mark">{icon("book", 24)}</span>CoursePilot</div>')
    with st.container(key='workspace_nav'):
        for dest, (label, _) in sections.items():
            st.button(label, key=f'nav_{dest}', type='primary' if dest == view else 'secondary',
                      on_click=navigate, args=(dest,), width='stretch')
    with st.container(key='workspace_preferences'), st.expander('Preferences', icon=':material/tune:'):
        strategy = st.radio('Follow-up strategy', ['Agent', 'Rule-based baseline'], key='strategy', disabled=active,
                            help='Agent selects the follow-up. The baseline always explains, then reinforces.')
        n_initial = st.slider('Initial questions', 3, 8, key='initial_count', disabled=active)
        st.caption('Settings are fixed once practice starts.' if active else 'Extra questions may follow a missed answer.')
        st.divider()
        api_key = st.text_input('OpenAI API key', type='password', value=os.environ.get('OPENAI_API_KEY', ''), disabled=active)
        model = st.text_input('Model', value=DEFAULT_MODEL, disabled=active)
        st.caption('Question generation uses your API account.')
    if has_materials:
        st.divider()
        files_count = len({c.file_name for c in ss.chunks})
        html(f'<div class="sidebar-library">{icon("file")}<div><strong>{files_count} course files</strong><span>In this workspace</span></div></div>')
        st.button('New session', icon=':material/add:', on_click=reset_session, width='stretch',
                  help='Clears this session. Download your report first to keep it.')
    mode = 'Offline sample' if ss.get('demo') else 'API key configured' if api_key.strip() else 'API key needed'
label, symbol = sections[view]
html(f'<div class="workspace-top"><span class="section-name">{icon(symbol, 19)}{label}</span>'
     f'<span class="session-mode"><i class="connection-dot {"ready" if api_key.strip() or ss.get("demo") else ""}"></i>{mode}</span></div>')
if ss.get('demo'):
    html('<div class="sample-banner">Offline sample · A small, fixed question bank with scripted follow-ups. No API calls; not an evaluation result.</div>')

# Overview is a real workspace home, with a direct entry into the current task.
if view == 'lab':
    agent_lab(ss.get('controller'), ss.get('snapshots', {}))
    st.stop()

if view == 'overview' and not has_materials:
    with st.container(key='study_cover'):
        copy, photo = st.columns([1.1, 1], gap='small')
        with copy, st.container(key='cover_copy'):
            html('<h1 class="cover-title">Practice from<br><em>your lectures.</em></h1>')
            st.write('Turn your notes and slides into questions. Follow each answer back to the page it came from.')
            st.button('Upload course materials', icon=':material/upload_file:', type='primary', on_click=navigate, args=('materials',))
        with photo:
            st.image(str(Path(__file__).parent / 'ui' / 'assets' / 'library.jpg'), width='stretch')
    first, second = st.columns(2, gap='medium')
    with first, st.container(key='entry_sample'):
        html(f'<div class="entry-symbol">{icon("book", 24)}</div>')
        st.subheader('Try a practice session')
        st.write('Work through a sample lecture and see how the next question changes after a missed answer.')
        st.button('Explore sample', on_click=sample_session, icon=':material/arrow_forward:')
    with second, st.container(key='entry_lab'):
        html(f'<div class="entry-symbol">{icon("branch", 24)}</div>')
        st.subheader('Inside the Agent Lab')
        st.write('Compare the Agent and baseline on the same scenarios, then inspect their follow-up decisions.')
        st.button('Open Agent Lab', on_click=navigate, args=('lab',), icon=':material/arrow_forward:')
    st.stop()

if view == 'materials' and not has_materials:
    st.title('Upload materials')
    upload_materials()
    st.stop()

if view == 'overview':
    ctl = ss.controller if active else None
    summary = ctl.summary() if ctl else None
    heading('Your study desk', 'Continue your practice or open a lecture in the library.')
    stat_cards([
        ('Course files', len({c.file_name for c in ss.chunks}), 'Available in your library', 'file'),
        ('Answers', len(ctl.state.attempts) if ctl else 0, 'Recorded this session', 'target'),
        ('Topics', len(ctl.state.topics) if ctl else '—', 'From your course material', 'book'),
    ])
    left, right = st.columns([1.4, 1], gap='large')
    with left, st.container(border=True, key='panel_resume'):
        st.subheader('Your next step')
        st.write('Your session review is ready.' if finished else 'Continue where you left off.' if active else 'Your materials are ready. Review them and prepare your questions.')
        st.button('View session review' if finished else 'Continue practice' if active else 'Prepare practice',
                  type='primary', on_click=navigate, args=('review' if finished else 'practice' if active else 'materials',), width='stretch')
        if ctl:
            attempt_trail(ctl)
    with right, st.container(border=True, key='panel_library_overview'):
        st.subheader('Course library')
        material_chart(ss.chunks)
    footer()
    st.stop()

# Course library -------------------------------------------------------
if view == 'materials':
    st.title('Materials')
    rep = ss.report
    stat_cards([
        ('Source files', len({c.file_name for c in ss.chunks}), 'PDF and presentation files', 'file'),
        ('Readable locations', len({(c.file_name, c.page_or_slide) for c in ss.chunks}), 'Pages / slides with text', 'book'),
        ('Text excerpts', len(ss.chunks), 'Source-linked material chunks', 'chart'),
    ])
    left, right = st.columns([1.8, 1], gap='large')
    with left, st.container(border=True, key='panel_library'):
        reader, coverage, upload = st.tabs(['Extraction Preview', 'Files', 'Upload'])
        with upload:
            if active:
                st.caption('Start a new session to study a different set of materials.')
                st.button('Start new course session', on_click=reset_session)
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
                html(f'<div class="document-heading">{icon("file", 18)}<span>{escape(selected)}</span><strong>PAGE / SLIDE {location}</strong></div>')
                for chunk in selected_chunks:
                    if chunk.page_or_slide == location:
                        st.write(chunk.text)
        with coverage:
            material_chart(ss.chunks)
    with right, st.container(border=True, key='panel_plan'):
        html(f'<div class="panel-title">{icon("target")}<h3>Practice plan</h3></div>')
        if active:
            st.write('Your session is already prepared.')
            st.caption('Reading your library keeps your practice and answers intact.')
            st.button('Back to practice' if not finished else 'Open session review', type='primary', on_click=navigate,
                      args=('practice' if not finished else 'review',), width='stretch')
        else:
            html(f'<div class="plan-count">{n_initial}<span>initial questions</span></div>')
            st.write(f'**{strategy}**')
            st.caption('Follow-ups are added when a concept needs more practice.')
            if st.button('Start practice', icon=':material/arrow_forward:', type='primary', width='stretch'):
                if not api_key.strip() or not model.strip():
                    st.error('Add your API key and model in Preferences.')
                else:
                    try:
                        with st.status('Preparing your practice…', expanded=True) as status:
                            st.write('01 · Connecting your course material')
                            llm = OpenAILLM(model=model.strip(), api_key=api_key.strip())
                            index = RetrievalIndex(ss.chunks)
                            st.write('02 · Finding course topics')
                            topics = extract_topics(ss.chunks, llm)
                            st.write('03 · Creating source-linked questions')
                            policy = AgentPolicy(llm) if strategy == 'Agent' else RuleBasedPolicy()
                            ctl = QuizController(index, topics, llm, policy, n_initial=n_initial)
                            if not ctl.start():
                                status.update(label='No supported questions generated', state='error')
                                st.error('Try materials with more explanatory text, or check your model configuration.')
                                st.stop()
                            ss.update(index=index, topics=topics, controller=ctl, feedback=None, workspace_view='practice', _scroll_to_top=True)
                            status.update(label='Practice ready', state='complete')
                    except LLMError as e:
                        st.error(str(e))
                        st.stop()
                    st.rerun()
            st.caption('Uses your API account to generate questions.')
    for name, pages in rep.skipped.items():
        st.warning(f'{name}: {len(pages)} page(s)/slide(s) had no usable text. Skipped: {pages[:15]}')
    for name, msg in rep.errors.items():
        st.error(f'{name}: {msg}')
    footer()
    st.stop()

if not active:
    st.title(label)
    st.info('Start a practice session to see questions and learning evidence here.')
    st.button('Open materials', on_click=navigate, args=('materials',))
    st.stop()

ctl: QuizController = ss.controller
summary = ctl.summary()

# Practice room --------------------------------------------------------
if view == 'practice':
    fb = ss.get('feedback')
    if ctl.finished and not fb:
        heading('Practice complete.', 'Your answers are ready to review.', 'PRACTICE ROOM')
        stat_cards([('Answered', summary['questions_answered'], 'Recorded attempts', 'target'),
                    ('Accuracy', f"{summary['accuracy']:.0%}", 'Stored answer keys', 'chart'),
                    ('Follow-ups', len(summary['activities']), 'Recorded activities', 'branch')])
        for topic in summary['review_topics']:
            st.write(topic, ' · '.join(summary['review_sources'].get(topic, [])))
        st.button('Explore analytics', on_click=navigate, args=('review',))
        st.button('Start another session', on_click=reset_session)
        footer()
        st.stop()
    heading('Answer review' if fb else f'Question {len(ctl.state.attempts) + 1}',
            'Review the evidence before moving on.' if fb else 'Choose the best answer based on your course materials.',
            None)
    left, right = st.columns([1.8, 1], gap='large')
    with right:
        learning_panel(ctl)
    with left:
        with st.container(border=True, key='panel_practice'):
            if fb:
                html(f'<div class="question-meta"><span class="status {"green" if fb.attempt.is_correct else "amber"}">{"Correct answer" if fb.attempt.is_correct else "Needs another look"}</span><span>{escape(fb.question.topic)}</span></div>')
                st.markdown(fb.question.prompt)
                answer = fb.attempt.selected_option
                with st.container(key='answer_selected'):
                    st.caption('YOUR ANSWER')
                    st.markdown(f'**{answer}** · {fb.question.options[OPTION_LETTERS.index(answer)]}')
                if not fb.attempt.is_correct:
                    with st.container(key='answer_correct'):
                        st.caption('CORRECT ANSWER')
                        st.markdown(f'**{fb.question.correct_option}** · {fb.question.options[OPTION_LETTERS.index(fb.question.correct_option)]}')
                st.write(fb.question.explanation)
                show_sources(fb.question.source_chunk_ids, 'Answer sources')
                if fb.explanation:
                    st.divider()
                    st.subheader('From your materials')
                    if not fb.explanation['supported']:
                        st.warning('Your materials do not provide enough evidence to support this explanation.')
                    st.write(fb.explanation['explanation'])
                    show_sources(fb.explanation['source_chunk_ids'], 'Explanation sources')
                if fb.decision:
                    html(f'<div class="next-step">{icon("branch")}<div><span>YOUR NEXT STEP</span><strong>{escape(fb.decision.action.capitalize())}</strong><p>{escape(fb.decision.reason)}</p></div></div>')
                    with st.expander('Follow-up details'):
                        st.write(f'Selected by: {fb.decision.policy}')
                        show_sources(fb.decision.source_chunk_ids, 'Decision sources')
                for note in fb.notes:
                    if ss.get('demo') and 'Could not generate a supported follow-up' in note:
                        note = 'This sample has no more follow-up questions for this concept. Continue with the next topic.'
                    st.caption(note)
                st.button('View session review' if ctl.finished else 'Next question', icon=':material/arrow_forward:',
                          type='primary', on_click=continue_practice, width='stretch')
            else:
                q = ctl.current()
                html(f'<div class="question-meta"><span class="status">{escape(q.purpose.capitalize())}</span><span>{escape(q.topic)}</span></div>')
                with st.container(key='question_text'):
                    st.markdown(q.prompt)
                if q.flagged:
                    st.warning(f'Question flagged for review: {q.flag_reason}')
                st.radio('Choose one answer', OPTION_LETTERS,
                         format_func=lambda letter: q.options[OPTION_LETTERS.index(letter)],
                         index=None, key=f'radio_{q.question_id}', label_visibility='collapsed', width='stretch')
                choice = ss.get(f'radio_{q.question_id}')
                st.caption('Select one answer. You can inspect the course sources below.')
                if st.button('Check answer', key=f'submit_{q.question_id}', icon=':material/check:', type='primary', disabled=choice is None, width='stretch'):
                    with st.spinner('Checking your answer and preparing the next step…'):
                        ss.feedback = ctl.answer(choice)
                        ss.setdefault('snapshots', {})[q.question_id] = deepcopy(ss.feedback)
                        ss._scroll_to_top = True
                    st.rerun()
                show_sources(q.source_chunk_ids)
        with st.expander('Session details'):
            st.write(f'Strategy: {ctl.policy.name}')
            st.caption('Scripted responses · no API calls' if ss.get('demo') else
                       f'Model calls: {ctl.llm.meter.calls} · Model time: {ctl.llm.meter.seconds:.1f}s')
    footer()
    st.stop()

# Session review -------------------------------------------------------
st.title('Learning analytics')
stat_cards([
    ('Questions answered', summary['questions_answered'], f"{summary['correct']} correct this session", 'target'),
    ('Topics explored', len(ctl.state.topics), f"{len(summary['review_topics'])} suggested for review", 'book'),
    ('Follow-up activities', len(summary['activities']), f'Strategy: {ctl.policy.name}', 'branch'),
])
insights, topics_tab, answers, journey = st.tabs(['Performance', 'Topics', 'History', 'Follow-up journey'])
with topics_tab:
    selected_topics = st.multiselect('Select topics', list(ctl.state.topics))
    topic_chart(ctl, selected_topics)
with insights:
    left, right = st.columns([1.5, 1], gap='large')
    with left:
        with st.container(border=True, key='panel_topic_review'):
            st.subheader('Performance by topic')
            topic_chart(ctl)
        with st.container(border=True, key='panel_review'):
            st.subheader('Your next reading list')
            if summary['review_topics']:
                for topic in summary['review_topics']:
                    html(f'<div class="reading-topic">{icon("book", 18)}<strong>{escape(topic)}</strong></div>')
                    refs = summary['review_sources'].get(topic, [])
                    for ref in refs:
                        st.caption(ref)
            else:
                st.write('No topics are currently flagged for review.')
            st.caption('One session is limited evidence. Keep practicing to strengthen these signals.')
    with right:
        with st.container(border=True, key='panel_accuracy'):
            st.subheader('Session accuracy')
            accuracy_ring(ctl.state.attempts)
            attempt_trail(ctl)
        with st.container(border=True, key='panel_activity'):
            st.subheader('Follow-up mix')
            activity_chart(summary['activities'])
with answers:
    rows = []
    for i, a in enumerate(ctl.state.attempts, 1):
        rows.append({'#': i, 'Topic': a.topic, 'Question': ctl.state.questions[a.question_id].prompt,
                     'Purpose': a.purpose, 'Your answer': a.selected_option, 'Correct key': a.correct_option,
                     'Result': 'Correct' if a.is_correct else 'Missed'})
    if rows:
        table = pd.DataFrame(rows)
        chosen = st.multiselect('Filter history by topic', list(ctl.state.topics))
        if chosen:
            table = table[table.Topic.isin(chosen)]
        st.dataframe(table, hide_index=True, width='stretch')
    else:
        st.info('No answers have been recorded yet.')
with journey:
    with st.container(border=True, key='panel_journey'):
        if summary['activities']:
            activity_timeline(summary['activities'])
        else:
            st.write('No follow-up activities were needed.')
st.download_button('Download session report',
                   json.dumps({'summary': summary, 'state': ctl.state.to_dict(), 'mode': 'sample' if ss.get('demo') else 'live'}, indent=2),
                   file_name='coursepilot_session.json', mime='application/json', icon=':material/download:')
footer()

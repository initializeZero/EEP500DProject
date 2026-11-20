"""Read-only research views for completed decisions and paired evaluation runs."""
from pathlib import Path
from html import escape

import altair as alt
import pandas as pd
import streamlit as st

from ui.components import html, heading

RESULTS = Path(__file__).resolve().parents[1] / 'eval' / 'results'
METRICS = {
    'action_acceptable': 'Allowed by annotation',
    'action_preferred': 'Matches preferred action',
    'weak_topics_exact': 'Exact weak-topic set',
    'citations_on_topic': 'Nonempty, on-topic citations',
    'grading_correct': 'Fixture grading check',
}


def comparison_chart(stats):
    """Grouped horizontal bars: blue ink for the Agent, pencil grey for the baseline, full metric names."""
    long = stats.reset_index().melt(id_vars='strategy', var_name='metric', value_name='value')
    long['strategy'] = long['strategy'].map({'agent': 'Agent', 'rule': 'Rule-based baseline'})
    axis = dict(labelFont='IBM Plex Sans', titleFont='IBM Plex Mono', labelColor='#1b2130', titleColor='#5d6472', gridColor='#e6eaf1', domainColor='#1b2130')
    return (alt.Chart(long).mark_bar(height=11).encode(
        x=alt.X('value:Q', title='Fraction of measured scenarios', scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format='%', **axis)),
        y=alt.Y('metric:N', title=None, sort=list(stats.columns), axis=alt.Axis(labelLimit=260, labelFontSize=13, **axis)),
        yOffset=alt.YOffset('strategy:N', sort=['Agent', 'Rule-based baseline']),
        color=alt.Color('strategy:N', scale=alt.Scale(domain=['Agent', 'Rule-based baseline'], range=['#2340b8', '#9aa0aa']),
                        legend=alt.Legend(title=None, orient='top', labelFont='IBM Plex Mono')),
        tooltip=['metric', 'strategy', alt.Tooltip('value:Q', format='.0%')],
    ).properties(height=alt.Step(30)).configure_view(stroke=None))


def decision_trace(ctl, snapshots):
    activities = ctl.state.activities if ctl else []
    if not activities:
        st.info('A missed answer can trigger a decision. Its recorded evidence will appear here.')
        return
    number = st.selectbox('Recorded event', range(len(activities)), index=len(activities)-1,
                          format_func=lambda i: f'{i+1} · {activities[i].topic} · {activities[i].action}')
    event = activities[number]
    fb = snapshots.get(event.after_question_id)
    q = ctl.state.questions.get(event.after_question_id)
    st.caption('Completed event replay · ordered for inspection')
    st.markdown(f'**{event.topic}**')
    if q:
        st.write(q.prompt)
    history = []
    for attempt in ctl.state.attempts:
        if attempt.topic == event.topic:
            history.append({'Answer': attempt.selected_option, 'Outcome': 'Correct' if attempt.is_correct else 'Missed'})
        if attempt.question_id == event.after_question_id:
            break
    with st.expander('Answer evidence', expanded=True):
        st.table(history[-4:])
    retrieved = getattr(fb, 'retrieved_ids', None)
    with st.expander('Lecture context'):
        if retrieved is None:
            st.caption('Retrieval snapshot unavailable for this event. Recorded citations follow.')
        for chunk in ctl.index.get(event.source_chunk_ids if retrieved is None else retrieved):
            st.markdown(f'**{chunk.citation}**')
            st.text(chunk.text)
    if event.policy == 'agent→fallback':
        st.warning('The Agent response failed validation or the call failed. The baseline supplied the action.')
    actions = 'Explain · Diagnose · Reinforce · Reassess' if event.policy.startswith('agent') else event.action.capitalize()
    if fb:
        result = 'No follow-up question queued'
        if fb.next_question:
            completed = next((a for a in ctl.state.attempts if a.question_id == fb.next_question.question_id), None)
            result = f'{fb.next_question.purpose.capitalize()} question queued'
            if completed:
                result += ' · Subsequently answered ' + ('correctly' if completed.is_correct else 'incorrectly')
        if fb.explanation:
            result += ' · Explanation returned'
        status = fb.topic_state.status
    else:
        result = status = 'Snapshot unavailable'
    steps = [('Available actions', actions), ('Selected action', f'{event.action} · {event.policy}'),
             ('Recorded reason', event.reason), ('Execution result', result), ('Topic status after grading', status)]
    if st.button('Replay recorded steps'):
        st.session_state.replay_revision = st.session_state.get('replay_revision', 0) + 1
    with st.container(key=f'trace_{number}_{st.session_state.get("replay_revision",0)}'):
        html(''.join(f'<section class="trace-step" data-step="{i+1:02d}" style="--delay:{i*80}ms"><strong>{name}</strong><p>{escape(value)}</p></section>' for i,(name,value) in enumerate(steps)))
    if fb:
        for note in fb.notes:
            st.caption(note)


def agent_lab(ctl, snapshots):
    heading('Lab notebook', 'Replay recorded follow-up decisions and compare the Agent with the rule-based baseline. Viewing performs no model calls.', '§ 05')
    trace, comparison, results = st.tabs(['Decision trace', 'Strategy comparison', 'Evaluation results'])
    with trace, st.container(key='sheet_trace'):
        decision_trace(ctl, snapshots)
    files = sorted(RESULTS.glob('*.csv'), reverse=True)
    with comparison:
        if not files:
            st.info('Run `python eval/run_eval.py --no-embeddings` to create an evaluation report.')
    if not files:
        with results:
            st.info('No evaluation CSV found under eval/results/.')
        return
    with comparison, st.container(key='sheet_compare'):
        path = st.selectbox('Evaluation run', files, format_func=lambda p: p.name)
        try:
            frame = pd.read_csv(path)
            required = {'scenario','strategy','action','model_calls','seconds',*list(METRICS)[:-1]}
            if missing := required.difference(frame.columns):
                raise ValueError('Missing columns: ' + ', '.join(sorted(missing)))
        except (OSError, ValueError, pd.errors.ParserError) as error:
            st.error(f'Cannot read this evaluation: {error}')
            return
        st.caption('Offline stub run · harness demonstration' if path.stem.endswith('_stub') else 'Recorded evaluation run')
        counts = pd.crosstab(frame.scenario, frame.strategy).reindex(columns=['agent','rule'], fill_value=0)
        paired = frame[frame.scenario.isin(counts.index[counts.ge(1).all(axis=1)]) & frame.strategy.isin(['agent','rule'])].copy()
        st.write(f'{paired.scenario.nunique()} paired scenarios out of {frame.scenario.nunique()} recorded.')
        if not paired.empty:
            for col in METRICS:
                if col in paired:
                    paired[col] = paired[col].astype(str).str.lower().map({'true':1.,'false':0.,'1':1.,'0':0.})
            for col in ['seconds','model_calls']:
                paired[col] = pd.to_numeric(paired[col], errors='coerce')
            cols = [col for col in METRICS if col in paired]
            stats = paired.groupby('strategy')[cols+['seconds','model_calls']].mean()
            st.altair_chart(comparison_chart(stats[cols].rename(columns=METRICS)), width='stretch')
            st.dataframe(stats.rename(columns={**METRICS,'seconds':'Seconds / decision','model_calls':'Calls / decision'}))
            st.caption('Each strategy names its own weak topics: the baseline applies the session status rule, the Agent judges from the answer record. Repeated Agent runs are averaged. The grading check tests every stored fixture key. Citation validity measures membership in the topic sources.')
            if 'grading_correct' not in paired:
                st.caption('Grading check unavailable in this older report.')
            if paired[cols+['seconds','model_calls']].isna().any().any():
                st.warning('Some measurements are missing. Means exclude missing values.')
            scenario = st.selectbox('Inspect paired scenario', paired.scenario.unique())
            st.dataframe(paired[paired.scenario.eq(scenario)], hide_index=True)
    with results, st.container(key='sheet_results'):
        st.subheader(path.name)
        st.dataframe(frame, hide_index=True)
        st.download_button('Download evaluation CSV', path.read_bytes(), file_name=path.name, mime='text/csv')

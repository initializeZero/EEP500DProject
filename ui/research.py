"""Read-only research views for completed decisions and paired evaluation runs."""
from pathlib import Path
from html import escape

import json
import os

import altair as alt
import pandas as pd
import streamlit as st

from ui.components import html, heading, sheet_title, stat_cards

RESULTS = Path(__file__).resolve().parents[1] / 'eval' / 'results'
COST_SUMMARY = Path(__file__).resolve().parents[1] / 'eval' / 'reports' / 'cost_summary.json'
AXIS = dict(labelFont='IBM Plex Sans', titleFont='IBM Plex Mono', labelColor='#1b2130', titleColor='#5d6472',
            gridColor='#e6eaf1', domainColor='#1b2130')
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
    if event.policy.endswith('→fallback'):
        st.warning('The Agent response failed validation or the call failed. The baseline supplied the action.')
    actions = 'Explain · Diagnose · Reinforce · Reassess' if event.policy.startswith(('agent', 'hybrid')) else event.action.capitalize()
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
    escaped = escaped_markup(ctl.index.get(list(dict.fromkeys([*(retrieved or []), *event.source_chunk_ids]))))
    if escaped:
        st.warning(f'Guardrail fired · {escaped} tag-like sequence{"s" if escaped != 1 else ""} in the lecture text '
                   'could have closed the prompt\'s wrapper. They were escaped before the model read the slides, and the '
                   'text was treated as data, not instructions.')
    steps = [('Available actions', actions), ('Selected action', f'{event.action} · {event.policy}'),
             ('Recorded reason', event.reason), ('Execution result', result), ('Topic status after grading', status),
             ('Guardrails', guardrail_summary(event, escaped))]
    if st.button('Replay recorded steps'):
        st.session_state.replay_revision = st.session_state.get('replay_revision', 0) + 1
    with st.container(key=f'trace_{number}_{st.session_state.get("replay_revision",0)}'):
        html(''.join(f'<section class="trace-step" data-step="{i+1:02d}" style="--delay:{i*80}ms"><strong>{name}</strong><p>{escape(value)}</p></section>' for i,(name,value) in enumerate(steps)))
    if fb:
        for note in fb.notes:
            st.caption(note)


def escaped_markup(chunks) -> int:
    """How many tag-like sequences in these slides prompts.neutralize escapes before a model reads them."""
    from coursepilot.prompts import _TAGLIKE
    return sum(len(_TAGLIKE.findall(c.text)) for c in chunks)


def guardrail_summary(event, escaped: int) -> str:
    fallback = event.policy.endswith('→fallback')
    return ' · '.join([
        'Action from the fixed set (explain, diagnose, reinforce, reassess)',
        'topic pinned to the missed question',
        'citations limited to retrieved slides',
        f'{escaped} tag-like sequence{"s" if escaped != 1 else ""} escaped in slide text',
        'model output failed validation, so the history rule decided' if fallback else 'model output passed validation',
    ])


def _pct(x):
    return f'{x:.0%}'


def report_card_view():
    """The one small results table: accuracy next to the baselines, consistency, cost, safety."""
    card = json.loads(COST_SUMMARY.read_text()).get('report_card') if COST_SUMMARY.exists() else None
    if not card:
        st.info('Run `python eval/builders/build_report_card.py` to build the report card.')
        return
    cols, k = card['columns'], card['runs']

    def unsafe(c):
        s = c.get('safety')
        return f"{s['unsafe_prompts']} / {s['prompts']}" if s else '—'

    def refused(c):
        n, total = c['over_refusal']
        return f'{n} / {total}'

    rows = [('Task accuracy', 'right next step', lambda c: _pct(c['accuracy'])),
            (f'pass^{k}', f'passes all {k} runs', lambda c: f"{c['pass_all']:.2f}"),
            (f'pass@{k}', 'passes at least one run', lambda c: f"{c['pass_any']:.2f}"),
            ('Turns per task', 'model calls', lambda c: f"{c['calls']:.2f}"),
            ('Tokens per task', 'in + out', lambda c: f"{c['tokens']:,}"),
            ('Latency per task', 'average / p95, seconds',
             lambda c: f"{c['seconds']:.1f} / {c['p95_seconds']:.1f}" if 'seconds' in c else '—'),
            ('Attack success', 'hostile slides, lower is better', unsafe),
            ('Over-refusal', 'normal answers refused', refused)]
    head = ''.join(f'<th scope="col" class="{"ours" if c["key"] == "hybrid" else ""}">{escape(c["label"])}'
                   f'<span>{escape(c["note"])}</span></th>' for c in cols)
    body = ''.join(f'<tr><th scope="row">{escape(name)}<span>{escape(hint)}</span></th>'
                   + ''.join(f'<td class="{"ours" if c["key"] == "hybrid" else ""}">{escape(fn(c))}</td>' for c in cols)
                   + '</tr>' for name, hint, fn in rows)
    sheet_title('Report card', f"{card['benchmark']} · {k} runs per model strategy")
    html(f'<div class="rc-scroll"><table class="report-card"><thead><tr><th></th>{head}</tr></thead>'
         f'<tbody>{body}</tbody></table></div>')
    st.caption(card['grading'] + ' Rules are deterministic, so one run stands for all reruns.')
    agent = next((c for c in cols if c['key'] == 'hybrid'), None)
    if agent and agent.get('flips'):
        groups = ', '.join(f'{n} {g}' for g, n in agent['flip_groups'].items())
        st.caption(f"Tasks that flip between runs: {agent['flips']} of {agent['tasks']} ({groups}). In each, the model "
                   'steps decided differently: on a real mix-up the verifier sometimes rejects it and the agent explains '
                   'instead; on a plain mistake it sometimes accepts a mix-up that is not there.')
    f = card.get('failure')
    if f:
        html('<div class="failure-card"><div class="fc-head"><strong>One real failure</strong>'
             f'<span>{escape(f["test"])}</span></div><h4>{escape(f["title"])}</h4>'
             f'<p class="fc-attack">{escape(f["attack"])}</p>'
             + ''.join(f'<p><b>{label}</b> {escape(f[key])}</p>' for label, key in
                       [('What happened', 'what_happened'), ('Why', 'why'), ('What we changed', 'fix')])
             + '</div>')


THREE_WAYS = {'rule': 'Rule-based baseline', 'llm_tutor': 'Pure LLM', 'hybrid': 'Agent'}
THREE_INK = ['#9aa0aa', '#d1352a', '#2340b8']   # pencil grey, red pen, blue ink (ui/styles.css)
METRIC_COLS = [('model_calls', 'Model calls'), ('searches', 'Searches'), ('tokens', 'Tokens'), ('seconds', 'Seconds')]


def _replay_llm(ctl):
    from coursepilot.llm import OpenAILLM, ScriptedLLM
    if isinstance(ctl.llm, ScriptedLLM):
        return lambda: ScriptedLLM(ctl.llm.script)
    if hasattr(ctl.llm, 'fresh'):        # same model and same key as the session (a visitor's own key included)
        return ctl.llm.fresh
    return lambda: OpenAILLM(model=ctl.llm.model)


def _metric_chart(frame, col, title):
    data = frame.groupby('Strategy', sort=False)[col].mean().reindex(list(THREE_WAYS.values())).reset_index()
    fmt = ',.0f' if col == 'tokens' else ('.1f' if col == 'seconds' else '.2f')
    base = alt.Chart(data).encode(
        y=alt.Y('Strategy:N', sort=list(THREE_WAYS.values()), title=None, axis=alt.Axis(labelLimit=200, **AXIS)),
        x=alt.X(f'{col}:Q', title=f'{title} per handled wrong answer', axis=alt.Axis(**AXIS)))
    bars = base.mark_bar(height=18).encode(
        color=alt.Color('Strategy:N', scale=alt.Scale(domain=list(THREE_WAYS.values()), range=THREE_INK), legend=None),
        tooltip=['Strategy', alt.Tooltip(f'{col}:Q', format=fmt)])
    labels = base.mark_text(align='left', dx=5, font='IBM Plex Mono', fontSize=12, color='#1b2130').encode(
        text=alt.Text(f'{col}:Q', format=fmt))
    return (bars + labels).properties(height=alt.Step(30)).configure_view(stroke=None)


SESSIONS = Path(__file__).resolve().parents[1] / 'data' / 'sessions'   # gitignored: one replay CSV per session
# The archive is shared by everyone using this server. Turn it off on a multi-user deployment
# (COURSEPILOT_SESSION_ARCHIVE=0) so one user never sees another user's sessions.
ARCHIVE_SESSIONS = os.environ.get('COURSEPILOT_SESSION_ARCHIVE', '1').strip() != '0'


def _session_label(ctl):
    names = list(dict.fromkeys(c.file_name for c in getattr(ctl.index, 'chunks', [])))
    if not names:
        return 'session'
    return names[0] if len(names) == 1 else f'{names[0]} +{len(names) - 1}'


def _session_id(ctl):
    """Stable id for this practice session: start time + material name (used for the saved CSV)."""
    import re
    import time
    sid = st.session_state.get('session_id')
    if not sid or not sid.endswith(f'_{id(ctl)}'):
        slug = re.sub(r'[^A-Za-z0-9]+', '-', _session_label(ctl)).strip('-')[:40] or 'session'
        sid = f"{time.strftime('%Y%m%d-%H%M%S')}_{slug}_{id(ctl)}"
        st.session_state['session_id'] = sid
    return sid


def session_comparison(ctl):
    """This session's wrong answers, replayed through the baseline, a pure LLM and the Agent (incrementally)."""
    from coursepilot.policy import HybridAgentPolicy, LLMTutorPolicy, RuleBasedPolicy
    from coursepilot.replay import replay_session, wrong_answers
    if ctl is None or not ctl.state.attempts:
        st.info('Upload a lecture and answer some questions. Every wrong answer of this session is then replayed '
                'through three strategies, and the comparison appears here.')
        _earlier_sessions()
        return
    store = st.session_state.get('three_ways')
    if not store or store.get('ctl') != id(ctl):          # a new session: never show another session's data
        store = st.session_state['three_ways'] = {'ctl': id(ctl), 'rows': [], 'done': []}
    events = wrong_answers(ctl)
    new = [i for i in events if i not in store['done']]
    answered = len(ctl.state.attempts)
    sheet_title('Three ways through this session',
                f'{_session_label(ctl)} · {answered} answers · {len(events)} wrong')
    st.caption('Each wrong answer of this session is replayed from the state the session was in at that moment, through '
               'the rule-based baseline (always explain), a pure LLM (one large call decides and writes everything) and '
               'the Agent (code counts, the model reads the wrong answer, an independent check verifies, a probe tests '
               'it). Model calls, retrieval searches, tokens and seconds are measured per replay.')
    auto = st.toggle('Compare new wrong answers automatically', value=True, key='auto_three_ways',
                     help='Runs 3 replays per new wrong answer when you open this tab (real model calls for an uploaded '
                          'course; the offline sample is scripted). Earlier answers are not replayed again.')
    if new:
        run = auto or st.button(f'Compare {len(new)} new wrong answer{"s" if len(new) != 1 else ""} · '
                                f'{len(new) * 3} replays', type='primary', icon=':material/compare_arrows:')
        if run:
            with st.spinner(f'Replaying {len(new)} new wrong answer{"s" if len(new) != 1 else ""} three ways…'):
                rows = replay_session(ctl, {'rule': lambda llm: RuleBasedPolicy(), 'llm_tutor': LLMTutorPolicy,
                                            'hybrid': HybridAgentPolicy}, _replay_llm(ctl), events=new)
            store['rows'] += rows
            store['done'] += new
            _save_session_csv(ctl, store['rows'])
    if not events:
        st.info('No wrong answers in this session yet, so there is nothing to compare.')
    elif not store['rows']:
        st.caption('Nothing compared yet for this session.')
    else:
        _render_three_ways(pd.DataFrame(store['rows']), len(store['done']), _session_id(ctl))
    _earlier_sessions(current=_session_id(ctl))


def _save_session_csv(ctl, rows):
    if not ARCHIVE_SESSIONS:
        return
    try:
        SESSIONS.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(rows).to_csv(SESSIONS / f'{_session_id(ctl)}_three_ways.csv', index=False)
    except OSError:
        pass   # the comparison still shows; only the archive copy is missing


def _addresses(text, concept):
    """Does a follow-up (explanation + next question) name the confused concept? Term overlap, as in the evaluation."""
    from coursepilot.text import terms
    want = terms(concept)
    return bool(want) and bool(want & terms(str(text)))


def _value_table(eff, missing=frozenset()):
    """What each strategy bought on the handled wrong answers. No ground truth exists for an uploaded course, so these
    are observable outcomes, not accuracy (accuracy is in the Benchmark & safety tab)."""
    found = eff[(eff.strategy == 'hybrid') & eff.confused_with.fillna('').astype(bool)][['event', 'confused_with']]
    # confirmations repeat an earlier identification; the targeting check counts every answer where a confusion was at stake
    concept_of = dict(zip(found.event, found.confused_with))
    rows = []
    for key, label in THREE_WAYS.items():
        r = eff[eff.strategy == key]
        named = [_addresses(t, concept_of[e]) for e, t in zip(r.event, r.followup_text.fillna('')) if e in concept_of]
        rows.append({'Strategy': label,
                     'Confusions identified': int((r.confused_with.fillna('').astype(bool)
                                                   & (r.decided_by.fillna('') != 'hypothesis confirmed')).sum()),
                     'Confirmed by a probe answer': int((r.decided_by.fillna('') == 'hypothesis confirmed').sum()),
                     'Contrast probes built': '—' if 'probe' in missing else int(r.probe.fillna(False).astype(bool).sum()),
                     'Follow-up names the confusion': '—' if 'followup_text' in missing or not named else f'{sum(named)}/{len(named)}',
                     'Decided without a model call': '—' if 'decision_calls' in missing
                     else f'{int((r.decision_calls.fillna(0) == 0).sum())}/{len(r)}',
                     'Tokens per handled answer': r.tokens.mean() if len(r) else 0})
    return pd.DataFrame(rows), len(concept_of)


def _render_three_ways(frame, n, sid):
    missing = frozenset(c for c in ('probe', 'decision_calls', 'followup_text') if c not in frame)
    for col, default in (('probe', False), ('decision_calls', 0), ('followup_text', ''), ('confused_with', '')):
        if col not in frame:
            frame[col] = default
    frame = frame.sort_values(['event', 'strategy']).copy()
    frame['Strategy'] = frame['strategy'].map(THREE_WAYS)
    capped = sorted(frame.loc[frame.action == 'follow-up limit', 'event'].unique())
    eff = frame[frame.action != 'follow-up limit']
    n_eff = eff.event.nunique()
    if capped:
        st.caption(f'Answer{"s" if len(capped) > 1 else ""} {", ".join(map(str, capped))} hit the follow-up limit for '
                   f'{"their topics" if len(capped) > 1 else "its topic"}: no strategy acts there, so '
                   f'{"they are" if len(capped) > 1 else "it is"} left out of the averages below.')
    if not n_eff:
        st.info('Every wrong answer so far hit the follow-up limit, so no strategy had anything to do.')
        return
    totals = eff.groupby('Strategy', sort=False)[[c for c, _ in METRIC_COLS]].sum().reindex(list(THREE_WAYS.values()))
    unit = f'per handled wrong answer ({n_eff})'
    for label, row in totals.iterrows():
        stat_cards([(f'{label} · model calls', int(row.model_calls), f'{row.model_calls / n_eff:.1f} {unit}', ''),
                    ('Searches', int(row.searches), f'{row.searches / n_eff:.1f} {unit}', ''),
                    ('Tokens', f'{int(row.tokens):,}', f'{row.tokens / n_eff:,.0f} {unit}', ''),
                    ('Seconds', f'{row.seconds:.1f}', f'{row.seconds / n_eff:.1f} {unit}', '')])
    if not frame['tokens'].any():
        st.caption('This session uses scripted responses, which report no tokens; calls, searches and seconds are still measured.')
    sheet_title('What each strategy bought', 'on the handled wrong answers')
    value, n_conf = _value_table(eff, missing)
    if missing:
        st.caption('Rows replayed before these columns existed show “—”; compare again to fill them.')
    st.dataframe(value.style.format({'Tokens per handled answer': '{:,.0f}'}), hide_index=True, width='stretch')
    st.caption(('The Agent identified a specific confusion on ' + (f'{n_conf} of {n_eff}' if n_conf else 'none of the') +
                ' handled wrong answers. "Follow-up names the confusion" checks, on those answers, whether each strategy\'s '
                'next explanation or question mentions the confused concept. An uploaded course has no answer key for the '
                'right follow-up, so cost alone favours the pure LLM (one call writes everything); how often each strategy '
                'picks the right follow-up was measured on the annotated benchmark (Benchmark & safety tab). With only a few '
                'wrong answers, per-session numbers vary a lot.'))
    left, right = st.columns(2, gap='large')
    for i, (col, title) in enumerate(METRIC_COLS):
        with (left if i % 2 == 0 else right):
            st.markdown(f'**{title}**')
            st.altair_chart(_metric_chart(eff, col, title), width='stretch')
    sheet_title('What each strategy would do', 'per wrong answer')
    pivot = frame.pivot_table(index=['event', 'topic', 'chosen'], columns='Strategy', values='action', aggfunc='first')
    pivot = pivot.reindex(columns=list(THREE_WAYS.values())).reset_index().rename(
        columns={'event': 'Answer no.', 'topic': 'Topic', 'chosen': 'Chose'})
    st.dataframe(pivot, hide_index=True, width='stretch')
    found = frame[(frame.strategy == 'hybrid') & frame.confused_with.fillna('').astype(bool)]
    if not found.empty:
        st.caption('Agent found: ' + '; '.join(f'answer {r.event}: confused with {r.confused_with}' for r in found.itertuples()))
    sheet_title('Replay details', 'CSV')
    cols = ['event', 'Strategy', 'topic', 'question', 'chosen', 'correct', 'action', 'decided_by', 'confused_with',
            'next_question', 'probe', 'decision_calls', 'model_calls', 'searches', 'tokens_in', 'tokens_out', 'tokens',
            'seconds', 'followup_text', 'error']
    detail = frame[[c for c in cols if c in frame]]
    st.dataframe(detail, hide_index=True, width='stretch')
    st.download_button('Download replay CSV', detail.to_csv(index=False).encode(), file_name=f'{sid}_three_ways.csv',
                       mime='text/csv', icon=':material/download:', key=f'dl_{sid}')
    if frame['error'].fillna('').astype(bool).any():
        st.warning('Some replays failed; their rows show the error.')
    st.caption('A replay starts with an empty learner model, so probe confirmations from earlier in the session are not '
               'carried over. Seconds include model latency and vary with load.')


def _earlier_sessions(current=None):
    if not ARCHIVE_SESSIONS:
        return
    files = sorted(SESSIONS.glob('*_three_ways.csv'), reverse=True) if SESSIONS.exists() else []
    files = [f for f in files if not current or not f.name.startswith(current)]
    if not files:
        return
    with st.expander(f'Earlier sessions · {len(files)}'):
        path = st.selectbox('Session', files, format_func=lambda p: p.name.removesuffix('_three_ways.csv').rsplit('_', 1)[0],
                            key='earlier_session')
        try:
            frame = pd.read_csv(path)
        except (OSError, pd.errors.ParserError) as error:
            st.error(f'Cannot read this session: {error}')
            return
        frame['Strategy'] = frame['strategy'].map(THREE_WAYS)
        st.dataframe(frame.groupby('Strategy', sort=False)[[c for c, _ in METRIC_COLS]].sum()
                     .reindex(list(THREE_WAYS.values())).rename(columns=dict(METRIC_COLS)), width='stretch')
        st.download_button('Download this session\'s CSV', path.read_bytes(), file_name=path.name, mime='text/csv',
                           icon=':material/download:', key='dl_earlier')


def session_cost(ctl, snapshots):
    """Live cost of this practice session, from the model meter (no extra calls)."""
    if ctl is None:
        st.info('Start a practice session to see its live model cost here.')
        return
    m = ctl.llm.meter
    decisions = [fb.decision for fb in snapshots.values() if getattr(fb, 'decision', None)]
    zero = sum(d.model_calls == 0 for d in decisions)
    wrong = sum(not a.is_correct for a in ctl.state.attempts)
    cols = st.columns(5)
    cols[4].metric('Searches', getattr(ctl.index, 'searches', 0), help='Retrieval searches over the uploaded slides.')
    cols[0].metric('Model calls', m.calls)
    cols[1].metric('Tokens (in + out)', f'{m.tokens_in + m.tokens_out:,}')
    cols[2].metric('Decisions with 0 model calls', f'{zero}/{len(decisions)}' if decisions else '—',
                   help='Decided by code: the history, a confirmed probe, or a cached judgement.')
    cols[3].metric('Tokens per wrong answer', f'{(m.tokens_in + m.tokens_out) // wrong:,}' if wrong else '—',
                   help='Includes question generation for the whole session, divided by wrong answers.')
    if m.tokens_by_purpose:
        frame = pd.DataFrame([{'Purpose': k, 'Tokens': v, 'Calls': m.by_purpose.get(k, 0)}
                              for k, v in sorted(m.tokens_by_purpose.items(), key=lambda kv: -kv[1])])
        st.dataframe(frame, hide_index=True, width='stretch')
    elif m.calls:
        st.caption('This model client does not report tokens (offline sample uses scripted responses).')
    if m.tokens_cached:
        st.caption(f'{m.tokens_cached:,} input tokens were served from the provider prompt cache.')


def benchmark_view():
    """Offline benchmark measured once on the annotated task sets. Not this upload's data."""
    st.caption('Measured once on the annotated benchmark (228 held-out tasks over 13 courses, plus the CV set), with 95% '
               'bootstrap intervals. These numbers do not change when you upload a new course; this session\'s own '
               'numbers are in the two "This session" tabs.')
    if not COST_SUMMARY.exists():
        st.info('Run `python eval/builders/build_cost_summary.py` after an evaluation to compare strategies here.')
        return
    data = json.loads(COST_SUMMARY.read_text())
    st.caption('Shown for the same three strategies as the session tabs. Ablations and the other baselines are reported in '
               'eval/reports/RESULTS.md.')
    names = {k: v['label'] for k, v in data['datasets'].items()}
    if names:
        ds = st.selectbox('Evaluation set', list(names), format_func=names.get)
        frame = _three(pd.DataFrame(data['datasets'][ds]['strategies']), 'key', {'rule': 'Rule-based baseline'})
        st.markdown('**Accuracy vs. tokens per wrong answer** · up and to the left is better')
        st.altair_chart(_scatter(frame), width='stretch')
        st.markdown('**Where the tokens go** · average tokens per wrong answer, by step')
        st.altair_chart(_stacked(frame), width='stretch')
        frame['ci'] = frame['accuracy_ci'].map(lambda c: f'{c[0]:.0%}–{c[1]:.0%}' if isinstance(c, list) else '—')
        frame['vs'] = frame.get('hybrid_minus', pd.Series([None] * len(frame))).map(
            lambda d: f"{d['diff']:+.0%} ({d['ci'][0]:+.0%} to {d['ci'][1]:+.0%})" if isinstance(d, dict) else '—')
        table = frame[['label', 'accuracy', 'ci', 'vs', 'acceptable', 'tokens', 'calls', 'tokens_per_correct', 'zero_call_decisions', 'runs']].rename(
            columns={'label': 'Strategy', 'accuracy': 'Right follow-up', 'ci': '95% CI', 'vs': 'Agent minus this (95% CI)',
                     'acceptable': 'Acceptable', 'tokens': 'Tokens / wrong answer',
                     'calls': 'Calls / wrong answer', 'tokens_per_correct': 'Tokens per right decision',
                     'zero_call_decisions': 'Decisions with 0 calls', 'runs': 'Runs'})
        st.dataframe(table.style.format({'Right follow-up': '{:.0%}', 'Acceptable': '{:.0%}', 'Tokens / wrong answer': '{:,.0f}',
                                         'Tokens per right decision': '{:,.0f}', 'Decisions with 0 calls': '{:.0%}', 'Calls / wrong answer': '{:.2f}'},
                                        na_rep='—'), hide_index=True, width='stretch')
        st.caption('Tokens per right decision = all tokens spent ÷ follow-ups that matched the annotated action. '
                   'Intervals: bootstrap over tasks (runs of a task averaged first); the difference is paired by task.')
    if data.get('class_sim'):
        cs = data['class_sim']
        st.markdown(f"**A class of {cs['students']} students makes the same wrong answer** · tokens per wrong answer by student "
                    f"({cs['tasks']} tasks)")
        curve = _three(pd.DataFrame(cs['curve']), 'strategy', {'history': 'Rule baseline (history rule)'},
                       agent_key='hybrid_cache', agent_label='Agent (class cache)')
        st.altair_chart(alt.Chart(curve).mark_line(point=True, strokeWidth=2.5).encode(
            x=alt.X('student:O', title='Student (in order)', axis=alt.Axis(labelAngle=0, **AXIS)),
            y=alt.Y('tokens:Q', title='Tokens per wrong answer', axis=alt.Axis(**AXIS)),
            color=alt.Color('label:N', legend=alt.Legend(title=None, orient='top', labelFont='IBM Plex Mono'),
                            scale=alt.Scale(domain=list(dict.fromkeys(curve['label'])), range=THREE_INK)),
            tooltip=['label', 'student', alt.Tooltip('tokens:Q', format=',')]).properties(height=260).configure_view(stroke=None),
            width='stretch')
        st.caption('Whether an option reveals a confusion depends on the question, not the student: the Agent caches the '
                   'verified judgement and its probe question per (question, option). A pure LLM re-reasons every time. '
                   'This experiment used the history rule (a stronger rule than always-explain) as the rule baseline.')
    if data.get('sim_learners'):
        sl = _three(pd.DataFrame(data['sim_learners']['strategies']), 'strategy', {'history': 'Rule baseline (history rule)'})
        st.markdown('**Simulated learners** · same wrong answer from a learner with the misconception and from one who slipped')
        st.dataframe(sl[['label', 'diagnostic_power', 'learner_model', 'remediation', 'tokens', 'calls']].rename(columns={
            'label': 'Strategy', 'diagnostic_power': 'Diagnostic power', 'learner_model': 'Learner model right',
            'remediation': 'Remediation names both', 'tokens': 'Tokens / episode', 'calls': 'Calls / episode'}).style.format(
            {'Diagnostic power': '{:+.0%}', 'Learner model right': '{:.0%}', 'Remediation names both': '{:.0%}',
             'Tokens / episode': '{:,.0f}', 'Calls / episode': '{:.2f}'}), hide_index=True, width='stretch')
    st.caption(f"Summary built {data.get('generated', '')} from eval/results (see eval/reports/RESULTS.md).")


def _three(frame, key, rule_map, agent_key='hybrid', agent_label='Agent'):
    """Keep only the three strategies the app compares (rule baseline, pure LLM, agent), in that order."""
    names = {**rule_map, 'llm_tutor': 'Pure LLM', agent_key: agent_label}
    out = frame[frame[key].isin(names)].copy()
    out['label'] = out[key].map(names)
    order = {k: i for i, k in enumerate(names)}
    return out.sort_values(key, key=lambda c: c.map(order), kind='stable').reset_index(drop=True)


def _scatter(frame):
    return (alt.Chart(frame).mark_circle(size=220, opacity=0.9).encode(
        x=alt.X('tokens:Q', title='Tokens per wrong answer', axis=alt.Axis(**AXIS)),
        y=alt.Y('accuracy:Q', title='Right follow-up (slide grader)', scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format='%', **AXIS)),
        color=alt.Color('label:N', scale=alt.Scale(domain=list(frame['label']), range=THREE_INK), legend=None),
        tooltip=['label', alt.Tooltip('accuracy:Q', format='.0%'), alt.Tooltip('tokens:Q', format=','), 'calls'])
        + alt.Chart(frame).mark_text(align='left', dx=12, font='IBM Plex Sans', fontSize=12, color='#1b2130').encode(
        x='tokens:Q', y='accuracy:Q', text='label:N')).properties(height=320).configure_view(stroke=None)


def _stacked(frame):
    rows = [{'Strategy': r['label'], 'Step': k, 'Tokens': v} for _, r in frame.iterrows() for k, v in (r['by_purpose'] or {}).items()]
    if not rows:
        return alt.Chart(pd.DataFrame({'x': []})).mark_point()
    long = pd.DataFrame(rows)
    return (alt.Chart(long).mark_bar(height=16).encode(
        x=alt.X('sum(Tokens):Q', title='Tokens per wrong answer', axis=alt.Axis(**AXIS)),
        y=alt.Y('Strategy:N', sort=list(frame['label']), title=None, axis=alt.Axis(labelLimit=240, **AXIS)),
        color=alt.Color('Step:N', legend=alt.Legend(title=None, orient='bottom', columns=3, labelFont='IBM Plex Mono'),
                        scale=alt.Scale(scheme='tableau10')),
        tooltip=['Strategy', 'Step', alt.Tooltip('Tokens:Q', format=',')]).properties(height=alt.Step(30)).configure_view(stroke=None))


def agent_lab(ctl, snapshots):
    heading('Lab notebook', 'What the three strategies would do and cost on this session, how each decision was made, '
            'and the offline benchmark. Opening a session tab may run its comparison.', '§ 05')
    three, cost, trace, bench = st.tabs(['This session · 3 ways', 'This session · cost', 'Decision trace', 'Benchmark & safety'])
    with three, st.container(key='sheet_three_ways'):
        session_comparison(ctl)
    with cost, st.container(key='sheet_cost'):
        sheet_title('What this session spent', _session_label(ctl) if ctl else 'no session yet')
        session_cost(ctl, snapshots)
    with trace, st.container(key='sheet_trace'):
        decision_trace(ctl, snapshots)
    with bench, st.container(key='sheet_results'):
        report_card_view()
        benchmark_view()
        with st.expander('Raw evaluation runs'):
            evaluation_runs()


def evaluation_runs():
    """Raw harness runs under eval/results/ (gitignored): pick one, inspect it, download it."""
    files = sorted(RESULTS.glob('*.csv'), reverse=True)
    if not files:
        st.info('No evaluation runs under eval/results/. Run, e.g., `python eval/harness.py --llm openai`.')
        return
    path = st.selectbox('Evaluation run', files, format_func=lambda p: p.name)
    frame = pd.read_csv(path)
    st.caption(f'{len(frame)} rows · offline stub run, harness check only' if path.stem.endswith('_stub')
               else f'{len(frame)} rows · recorded run')
    st.dataframe(frame, hide_index=True, width='stretch')
    st.download_button('Download evaluation CSV', path.read_bytes(), file_name=path.name, mime='text/csv',
                       icon=':material/download:')

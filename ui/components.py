"""Small, accessible visual components derived from session data."""
from __future__ import annotations

from collections import Counter
from html import escape

import streamlit as st


def html(markup):
    st.markdown(markup, unsafe_allow_html=True)


def icon(name, size=20):
    paths = {
        "desk": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10h18M10 10v10"/>',
        "book": '<path d="M12 6c-3-2-6-2-9-1v14c3-1 6-1 9 1 3-2 6-2 9-1V5c-3-1-6-1-9 1Z"/><path d="M12 6v14"/>',
        "file": '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9Z"/><path d="M14 3v6h6M8 13h8M8 17h5"/>',
        "target": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
        "chart": '<path d="M4 4v16h16M8 15v-4M12 15V7M16 15v-6"/>',
        "arrow": '<path d="M5 12h14m-5-5 5 5-5 5"/>',
        "check": '<path d="m5 12 4 4L19 6"/>',
        "branch": '<path d="M6 5v9a4 4 0 0 0 4 4h8M6 10h8a4 4 0 0 0 4-4V5"/><circle cx="6" cy="3" r="2"/><circle cx="18" cy="3" r="2"/><circle cx="20" cy="18" r="2"/>',
    }
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{paths.get(name, paths["book"])}</svg>'


def heading(title, subtitle, eyebrow=None):
    if eyebrow:
        html(f'<div class="eyebrow">{escape(eyebrow)}</div>')
    st.title(title)
    html(f'<p class="intro">{escape(subtitle)}</p>')


def stat_cards(items):
    cells = []
    for name, value, detail, symbol in items:
        cells.append(f'<div class="stat-card"><div class="stat-top">{icon(symbol)}<span>{escape(name)}</span></div>'
                     f'<div class="stat-value">{escape(str(value))}</div><div class="stat-detail">{escape(detail)}</div></div>')
    html('<div class="stat-grid">' + ''.join(cells) + '</div>')


def process_map():
    html(f'<div class="process-map"><div class="card-eyebrow">THE ADAPTIVE LOOP</div>'
         '<h3>One answer.<br>A more useful next step.</h3>'
         f'<div class="map-node map-source">{icon("book")}<span>Your course materials</span><span class="node-dot"></span></div>'
         '<div class="map-connector"></div>'
         f'<div class="map-node map-question">{icon("target")}<span>Practice a concept</span><span class="node-dot"></span></div>'
         '<div class="map-connector branch-line"></div>'
         '<div class="map-actions"><span>Explain</span><span>Diagnose</span><span>Reinforce</span><span>Reassess</span></div>'
         '<p class="map-note">After a missed answer, the strategy chooses one follow-up.</p></div>')


def accuracy_ring(attempts):
    n = len(attempts)
    right = sum(a.is_correct for a in attempts)
    ratio = right / n if n else 0
    arc = 314.16 * ratio
    label = f"{ratio:.0%}" if n else "—"
    accessible = f"Session accuracy: {label}. {right} correct out of {n} answers."
    html(f'<div class="ring-layout"><div class="ring" role="img" aria-label="{escape(accessible)}">'
         '<svg viewBox="0 0 120 120" aria-hidden="true"><circle class="ring-track" cx="60" cy="60" r="50"/>'
         f'<circle class="ring-value" cx="60" cy="60" r="50" stroke-dasharray="{arc:.2f} 314.16" style="--arc:{arc:.2f};opacity:{1 if ratio else 0}"/></svg>'
         f'<div class="ring-text"><strong>{label}</strong><span>accuracy</span></div></div>'
         f'<div class="ring-legend"><div><span class="legend-dot correct"></span><strong>{right}</strong> correct</div>'
         f'<div><span class="legend-dot missed"></span><strong>{n - right}</strong> missed</div></div></div>')


def attempt_trail(ctl):
    attempts = ctl.state.attempts
    if not attempts:
        html('<div class="empty-trail"><span></span><span></span><span></span><span></span><span></span></div>'
             '<p class="small-note">Your answer history will appear here.</p>')
        return
    cells = []
    start = max(0, len(attempts) - 24)
    for i, a in enumerate(attempts[start:], start=start + 1):
        result = "Correct" if a.is_correct else "Missed"
        title = escape(f"Question {i} · {a.topic} · {result}", quote=True)
        cells.append(f'<span class="trail-cell {"correct" if a.is_correct else "missed"}" tabindex="0" title="{title}" aria-label="{title}">{i}{"✓" if a.is_correct else "×"}</span>')
    html('<div class="attempt-trail" aria-label="Recent answers">' + ''.join(cells) + '</div>')
    st.caption("Recent answers · ✓ correct · × missed")


def topic_chart(ctl, topics=None):
    for t in ctl.state.topics.values():
        if topics and t.topic not in topics:
            continue
        attempts = ctl.state.topic_attempts(t.topic)
        n = len(attempts)
        right = sum(a.is_correct for a in attempts)
        width = 100 * right / n if n else 0
        tone = "amber" if t.status in {"needs practice", "review recommended"} else ""
        html(f'<div class="topic-item"><div class="topic-label"><span>{escape(t.topic)}</span>'
             f'<strong>{right}/{n}</strong></div><div class="evidence-track" role="img" aria-label="{escape(t.topic)}: {right} correct out of {n} answers">'
             f'<span style="width:{width:.2f}%"></span></div><div class="topic-foot"><span class="status {tone}">{escape(t.status.capitalize())}</span></div></div>')
    st.caption("Bars show correct answers, not mastery. Topic signals reflect this session only.")


def initial_progress(ctl):
    initial_ids = {q.question_id for q in ctl.state.questions.values() if q.purpose == "initial"}
    answered = {a.question_id for a in ctl.state.attempts} & initial_ids
    n = len(initial_ids)
    cells = ''.join(f'<span class="{"complete" if i < len(answered) else ""}"></span>' for i in range(n))
    html(f'<div class="progress-label"><span>Initial pass</span><strong>{len(answered)} / {n}</strong></div>'
         f'<div class="pass-track" role="img" aria-label="{len(answered)} of {n} initial questions answered">{cells}</div>')
    st.caption(f"{len(ctl.queue)} queued · Follow-ups adapt to your answers")


def material_chart(chunks):
    by_file = {}
    for c in chunks:
        by_file.setdefault(c.file_name, set()).add(c.page_or_slide)
    maximum = max(map(len, by_file.values()), default=1)
    rows = []
    for name, pages in by_file.items():
        width = 100 * len(pages) / maximum
        rows.append(f'<div class="material-row"><div class="material-row-label">{icon("file", 17)}<span>{escape(name)}</span><strong>{len(pages)}</strong></div>'
                    f'<div class="material-track"><span style="width:{width:.2f}%"></span></div></div>')
    html('<div class="material-chart" aria-label="Usable pages or slides by file">' + ''.join(rows) + '</div>')
    st.caption("Pages / slides containing usable text")


def activity_chart(activities):
    counts = Counter(a["action"] for a in activities)
    total = sum(counts.values())
    if not total:
        html('<div class="empty-state">No follow-up activities were needed in this session.</div>')
        return
    segments = ''.join(f'<span class="activity-{action}" style="width:{100 * counts[action] / total:.2f}%" title="{action}: {counts[action]}"></span>'
                       for action in ("explain", "diagnose", "reinforce", "reassess") if counts[action])
    html('<div class="activity-stack" role="img" aria-label="Follow-up activity distribution">' + segments + '</div>'
         '<div class="activity-legend">' + ''.join(f'<div><span class="legend-dot activity-{action}"></span><span>{action.capitalize()}</span><strong>{counts[action]}</strong></div>'
         for action in ("explain", "diagnose", "reinforce", "reassess")) + '</div>')


def activity_timeline(activities):
    for i, activity in enumerate(activities):
        html(f'<div class="timeline-item"><div class="timeline-dot">{i + 1}</div><div><div class="timeline-title">'
             f'{escape(activity["action"].capitalize())}<span>{escape(activity["policy"])}</span></div>'
             f'<strong>{escape(activity["topic"])}</strong><p>{escape(activity["reason"])}</p></div></div>')

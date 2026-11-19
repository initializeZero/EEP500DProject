"""Exam-paper visual components derived from session data.

Every renderer escapes dynamic text before interpolating it into markup.
"""
from __future__ import annotations

import re
from collections import Counter
from html import escape

import streamlit as st

from coursepilot.models import OPTION_LETTERS

ACTIONS = ("explain", "diagnose", "reinforce", "reassess")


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
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
            f'stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
            f'{paths.get(name, paths["book"])}</svg>')


# ---- Page furniture ---------------------------------------------------------

def desk_status(mode, ready, sample=False, files=None, detail=None):
    """Compact status for the floating desk toolbar: connection mode, library size, sample stamp."""
    stamp = '<span class="stamp small red" title="Scripted sample: no API calls, not an evaluation result">Sample · not graded</span>' if sample else ''
    files_text = f'<span class="sep">·</span><span>{files} file{"s" if files != 1 else ""}</span>' if files is not None else ''
    tip = f' title="{escape(detail, quote=True)}"' if detail else ''
    html(f'<div class="desk-status"{tip}><i class="ink-dot {"ready" if ready else ""}"></i><span>{escape(mode)}</span>{files_text}{stamp}</div>')


PEN_UNDERLINE = ('<svg class="pen-underline" viewBox="0 0 300 14" preserveAspectRatio="none" aria-hidden="true">'
                 '<path pathLength="1" d="M3 9 C55 4 110 11 165 7 S255 4 297 8"/></svg>')
PEN_LOOP = ('<svg class="pen-loop" viewBox="0 0 300 110" preserveAspectRatio="none" aria-hidden="true">'
            '<path pathLength="1" d="M236 16 C292 26 304 82 236 98 C170 113 70 110 26 88 C-6 70 6 30 70 16 C130 3 214 4 282 30"/></svg>')
RING = ('<svg class="ring" viewBox="0 0 44 44" aria-hidden="true">'
        '<path pathLength="1" d="M23 4 C34 4 41 12 40 23 C39 34 30 41 19 40 C9 39 3 30 5 19 C7 10 15 4 27 6"/></svg>')


def brand():
    """Logo: a mini bubble sheet with one filled answer and a red tick, plus a two-weight wordmark."""
    return ('<div class="brand" role="img" aria-label="CoursePilot">'
            '<svg class="brand-mark" viewBox="0 0 48 48" aria-hidden="true">'
            '<rect class="sheet" x="3" y="5" width="34" height="40" rx="3"/>'
            '<circle cx="13" cy="17" r="4.2"/><circle class="filled" cx="27" cy="17" r="4.2"/>'
            '<circle cx="13" cy="31" r="4.2"/><circle cx="27" cy="31" r="4.2"/>'
            '<path class="tick" pathLength="1" d="M17 27 C20 31 22 34 24 37 C29 26 36 14 46 3"/></svg>'
            '<span class="brand-words"><span class="brand-name">Course<b>Pilot</b></span>'
            '<span class="brand-sub">Practice exams from your slides</span></span></div>')


def heading(title, subtitle, eyebrow=None):
    eyebrow_markup = f'<div class="eyebrow">{escape(eyebrow)}</div>' if eyebrow else ''
    html(f'<div class="page-head">{eyebrow_markup}<h1>{escape(title)}</h1>{PEN_UNDERLINE}<p class="intro">{escape(subtitle)}</p></div>')


def pen_circle(text):
    """Inline words circled in red pen; the loop draws itself on load."""
    return f'<span class="pen-circled">{escape(text)}{PEN_LOOP}</span>'


PEN_SQUIGGLE = ('<svg class="pen-squiggle" viewBox="0 0 100 12" preserveAspectRatio="none" aria-hidden="true">'
                '<path pathLength="1" d="M2 7 C10 1 16 11 24 6 S38 1 46 6 S60 11 68 6 S82 1 90 6 S97 9 98 7"/></svg>')


def pen_miss(text, note='asked again'):
    """A word underlined with a red squiggle plus a small handwritten margin note."""
    return (f'<span class="pen-missed">{escape(text)}{PEN_SQUIGGLE}'
            f'<span class="pen-note" aria-hidden="true">&#8634; {escape(note)}</span></span>')


def sticky_note(text, title='Note'):
    """A taped yellow note for one short tip."""
    html(f'<aside class="sticky-note"><span>{escape(title)}</span><p>{escape(text)}</p></aside>')


def teacher_comment(correct, answered, show_score=True):
    """Handwritten end-of-paper comment. A session comment, not a grade."""
    if not answered:
        return
    ratio = correct / answered
    text = ('Excellent work. Keep this pace.' if ratio >= .8 else
            'Good effort. Reread the circled topics.' if ratio >= .5 else
            "Let's go over these pages again.")
    score = f'<span class="tc-score">{correct}/{answered}</span>' if show_score else ''
    html(f'<div class="teacher-comment">{score}'
         f'<p>{escape(text)}</p>{PEN_UNDERLINE}<small>Session comment · one session, not a grade</small></div>')


def sheet_title(title, note=None):
    note_markup = f'<span>{escape(note)}</span>' if note else ''
    html(f'<div class="sheet-title"><strong>{escape(title)}</strong>{note_markup}</div>')


def stat_cards(items):
    """A joined tally box, like the score table on an exam cover. symbol is accepted for compatibility."""
    cells = ''.join(f'<div class="tally-cell"><span class="tally-label">{escape(name)}</span>'
                    f'<strong class="tally-value">{escape(str(value))}</strong><span class="tally-detail">{escape(detail)}</span></div>'
                    for name, value, detail, _symbol in items)
    html(f'<div class="tally">{cells}</div>')


# ---- Answer sheet -----------------------------------------------------------

def marked_options(options, correct, selected):
    """Options as a graded bubble sheet. Returns markup so the cover specimen can reuse it."""
    rows = []
    for letter, text in zip(OPTION_LETTERS, options):
        classes = ['opt']
        mark = ''
        if letter == selected:
            classes.append('chosen')
        if letter == correct:
            classes.append('key')
            mark = '<span class="pen-mark">✓</span>'
        elif letter == selected:
            classes.append('wrong')
            mark = '<span class="pen-mark">✗</span>'
        label = ' · '.join(filter(None, ['your answer' if letter == selected else '', 'answer key' if letter == correct else '']))
        sr = f'<span class="sr-only"> ({label})</span>' if label else ''
        ring = RING if letter == correct else ''
        rows.append(f'<li class="{" ".join(classes)}"><span class="bubble">{letter}{ring}</span>'
                    f'<span class="opt-text"><span class="ink">{escape(text)}</span>{sr}</span>{mark}</li>')
    return '<ol class="marked-options">' + ''.join(rows) + '</ol>'


def verdict(is_correct, citation=None):
    """The grader's handwritten note in the corner of the sheet."""
    if is_correct:
        text = '✓ Correct'
    else:
        # "lec1_optimization.pdf, p. 4" reads as "lec1_optimization p. 4" in the margin.
        short = re.sub(r'\.(pdf|pptx)\b,?', '', citation, flags=re.I) if citation else None
        text = f'✗ See {short}' if short else '✗ Review this'
    return f'<span class="verdict {"right" if is_correct else "wrong"}">{escape(text)}</span>'


# ---- Grading table ----------------------------------------------------------

def accuracy_ring(attempts):
    """Score circled in red pen. Name kept for interface compatibility."""
    n = len(attempts)
    right = sum(a.is_correct for a in attempts)
    accessible = f"Session score: {right} correct out of {n} answers." if n else "No answers graded yet."
    figure = (f'<span class="num">{right}</span><span class="slash">/</span><span class="den">{n}</span>' if n
              else '<span class="num muted">–</span>')
    with st.container(key=f'score_{right}_{n}'):  # new key per score -> the circle redraws
        _score_mark(n, accessible, figure)


def _score_mark(n, accessible, figure):
    html(f'<div class="score-mark{"" if n else " empty"}" role="img" aria-label="{escape(accessible)}">'
         '<svg viewBox="0 0 200 120" aria-hidden="true" preserveAspectRatio="none">'
         '<path class="pen-circle" pathLength="1" d="M38 70 C30 34 86 14 130 18 C172 22 190 50 180 78 C168 106 96 112 56 100 C26 91 18 62 44 38"/></svg>'
         f'<div class="score-figure">{figure}</div></div>')


def attempt_trail(ctl):
    attempts = ctl.state.attempts
    start = max(0, len(attempts) - 10)
    shown = list(enumerate(attempts[start:], start=start + 1))
    heads = ''.join(f'<th scope="col">{i}</th>' for i, _ in shown) or ''.join('<th scope="col">·</th>' for _ in range(5))
    marks = []
    for i, a in shown:
        title = escape(f"Question {i} · {a.topic} · {'Correct' if a.is_correct else 'Missed'}", quote=True)
        marks.append(f'<td class="{"right" if a.is_correct else "wrong"}" title="{title}">{"✓" if a.is_correct else "✗"}</td>')
    marks = ''.join(marks) or ''.join('<td></td>' for _ in range(5))
    with st.container(key=f'marks_{len(attempts)}'):  # new key per answer -> only the newest mark is written in
        html('<div class="grade-scroll"><table class="grade-table" aria-label="Recent answers">'
             f'<tr><th scope="row">Q</th>{heads}</tr><tr><th scope="row">Mark</th>{marks}</tr></table></div>')
    if not attempts:
        html('<p class="small-note">Marks appear here as you answer.</p>')


def initial_progress(ctl):
    initial_ids = {q.question_id for q in ctl.state.questions.values() if q.purpose == "initial"}
    answered = len({a.question_id for a in ctl.state.attempts} & initial_ids)
    n = len(initial_ids)
    bubbles = ''.join(f'<span class="{"filled" if i < answered else ""}{" latest" if i == answered - 1 else ""}"></span>' for i in range(n))
    with st.container(key=f'pass_{answered}_{n}_{len(ctl.queue)}'):  # new key when it changes -> newest bubble fills
        html(f'<div class="pass-row" role="img" aria-label="{answered} of {n} initial questions answered">'
             f'<span class="pass-label">Initial pass</span><span class="pass-bubbles">{bubbles}</span>'
             f'<strong>{answered}/{n}</strong></div>'
             f'<p class="small-note">{len(ctl.queue)} queued · follow-ups adapt to your answers</p>')


STAMPS = {"needs practice": "red", "review recommended": "red soft", "possibly mastered": "blue"}


def topic_chart(ctl, topics=None):
    """One keyed block per topic. The key carries the row's marks, so a rerun redraws (and re-animates) only the
    rows whose marks changed; unchanged rows keep their DOM and stay still."""
    rows = []
    for t in ctl.state.topics.values():
        if topics and t.topic not in topics:
            continue
        attempts = ctl.state.topic_attempts(t.topic)
        n = len(attempts)
        right = sum(a.is_correct for a in attempts)
        width = 100 * right / n if n else 0
        status_slug = re.sub(r'\W+', '_', t.status)
        rows.append((f'topic_{len(rows)}_{right}_{n}_{status_slug}', f'<div class="topic-row"><div class="topic-line"><span>{escape(t.topic)}</span><strong>{right}/{n}</strong></div>'
                    f'<div class="highlight-track" role="img" aria-label="{escape(t.topic)}: {right} correct out of {n} answers">'
                    f'<span style="width:{width:.2f}%"></span></div>'
                    f'<span class="stamp small {STAMPS.get(t.status, "")}">{escape(t.status)}</span></div>'))
    with st.container(key='topic_rows', gap=None):
        for key, row in rows:
            with st.container(key=key):
                html(row)
    st.caption("Highlight length = correct answers, not mastery. Signals cover this session only.")


def material_chart(chunks):
    by_file = {}
    for c in chunks:
        by_file.setdefault(c.file_name, set()).add(c.page_or_slide)
    maximum = max(map(len, by_file.values()), default=1)
    rows = ''.join(f'<div class="topic-row"><div class="topic-line"><span>{escape(name)}</span><strong>{len(pages)} pp.</strong></div>'
                   f'<div class="highlight-track"><span style="width:{100 * len(pages) / maximum:.2f}%"></span></div></div>'
                   for name, pages in by_file.items())
    html(f'<div aria-label="Usable pages or slides by file">{rows}</div>')
    st.caption("Pages / slides containing usable text")


def activity_chart(activities):
    counts = Counter(a["action"] for a in activities)
    total = sum(counts.values())
    if not total:
        html('<div class="empty-state">No follow-up activities were needed in this session.</div>')
        return
    segments = ''.join(f'<span class="act-{a}" style="width:{100 * counts[a] / total:.2f}%" title="{a}: {counts[a]}"></span>'
                       for a in ACTIONS if counts[a])
    legend = ''.join(f'<div><i class="act-{a}"></i><span>{a.capitalize()}</span><strong>{counts[a]}</strong></div>' for a in ACTIONS)
    html(f'<div class="act-stack" role="img" aria-label="Follow-up activity distribution">{segments}</div><div class="act-legend">{legend}</div>')


def activity_timeline(activities):
    entries = ''.join(f'<li><span class="entry-no">{i + 1:02d}</span><div><div class="entry-title">{escape(a["action"].capitalize())}'
                      f'<span>{escape(a["policy"])}</span></div><strong>{escape(a["topic"])}</strong><p>{escape(a["reason"])}</p></div></li>'
                      for i, a in enumerate(activities))
    html(f'<ol class="lab-entries">{entries}</ol>')

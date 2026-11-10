"""CoursePilot Streamlit demo.  Run:  streamlit run app.py"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from coursepilot.generation import extract_topics
from coursepilot.llm import DEFAULT_MODEL, LLMError, OpenAILLM
from coursepilot.models import OPTION_LETTERS
from coursepilot.parsing import MAX_FILES, ParseError, parse_files
from coursepilot.policy import AgentPolicy, RuleBasedPolicy
from coursepilot.retrieval import RetrievalIndex
from coursepilot.workflow import QuizController

st.set_page_config(page_title="CoursePilot", layout="wide")
ss = st.session_state

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.header("Settings")
    api_key = st.text_input("OpenAI API key", type="password", value=os.environ.get("OPENAI_API_KEY", ""))
    model = st.text_input("Model", value=DEFAULT_MODEL)
    strategy = st.radio("Follow-up strategy", ["Agent", "Rule-based baseline"])
    n_initial = st.slider("Initial quiz length", 3, 8, 5)
    if st.button("Reset session"):
        for k in list(ss.keys()):
            del ss[k]
        st.rerun()


def cite(cid: str) -> str:
    c = ss.index.by_id.get(cid) if "index" in ss else None
    return c.citation if c else cid


def show_sources(ids: list[str]):
    if not ids:
        return
    with st.expander(f"Sources ({len(ids)})"):
        for cid in ids:
            c = ss.index.by_id.get(cid)
            if c:
                st.markdown(f"**{c.citation}**")
                st.caption(c.text[:600] + ("…" if len(c.text) > 600 else ""))


st.title("CoursePilot")
st.caption("Course-grounded adaptive practice. Topic labels reflect this session's answers only.")

# ------------------------------------------------------------------ 1. upload
if "chunks" not in ss:
    st.subheader("1. Upload lecture materials")
    files = st.file_uploader(f"PDF or PPTX (up to {MAX_FILES})", type=["pdf", "pptx"], accept_multiple_files=True)
    if files and st.button("Extract text"):
        if len(files) > MAX_FILES:
            st.error(f"Please upload at most {MAX_FILES} files.")
            st.stop()
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for f in files:
                p = Path(tmp) / Path(f.name).name
                p.write_bytes(f.getbuffer())
                paths.append(p)
            try:
                report = parse_files(paths, [f.name for f in files])
            except ParseError as e:
                st.error(str(e))
                st.stop()
        for name, msg in report.errors.items():
            st.error(f"{name}: {msg}")
        if report.chunks:
            ss.chunks, ss.report = report.chunks, report
            st.rerun()
    st.stop()

# ------------------------------------------------------------------ 2. preview + generate
if "controller" not in ss:
    st.subheader("2. Extraction preview")
    rep = ss.report
    df = pd.DataFrame([{"file": c.file_name, "location": c.citation.split(", ")[-1], "chars": len(c.text),
                        "preview": c.text[:120]} for c in ss.chunks])
    st.dataframe(df, width="stretch", hide_index=True)
    for name, pages in rep.skipped.items():
        st.warning(f"{name}: no usable text on {len(pages)} page(s)/slide(s): {pages[:15]}")
    for name, msg in rep.errors.items():
        st.error(f"{name}: {msg}")
    if st.button("Generate initial quiz", type="primary"):
        if not api_key:
            st.error("Add an OpenAI API key in the sidebar.")
            st.stop()
        try:
            with st.spinner("Indexing and generating questions…"):
                llm = OpenAILLM(model=model, api_key=api_key)
                ss.index = RetrievalIndex(ss.chunks)
                ss.topics = extract_topics(ss.chunks, llm)
                policy = AgentPolicy(llm) if strategy == "Agent" else RuleBasedPolicy()
                ctl = QuizController(ss.index, ss.topics, llm, policy, n_initial=n_initial)
                if not ctl.start():
                    st.error("Could not generate any supported questions from these materials.")
                    st.stop()
                ss.controller, ss.feedback = ctl, None
        except LLMError as e:
            st.error(str(e))
            st.stop()
        st.rerun()
    st.stop()

ctl: QuizController = ss.controller

# ------------------------------------------------------------------ 3. quiz
left, right = st.columns([3, 2])
with right:
    st.subheader("Topic status")
    st.dataframe(pd.DataFrame([{"topic": t.topic, "status": t.status, "evidence": t.evidence_summary}
                               for t in ctl.state.topics.values()]), hide_index=True, width="stretch")
    st.caption(f"Strategy: {ctl.policy.name} · model calls: {ctl.llm.meter.calls} · "
               f"{ctl.llm.meter.seconds:.1f}s in model")

with left:
    fb = ss.get("feedback")
    if fb:
        q = fb.question
        if fb.attempt.is_correct:
            st.success(f"Correct — {q.correct_option}. {q.explanation}")
        else:
            st.error(f"Not quite. You chose {fb.attempt.selected_option}; the answer is {q.correct_option}. {q.explanation}")
        show_sources(q.source_chunk_ids)
        if fb.decision:
            st.info(f"**Next step: {fb.decision.action}** ({fb.decision.policy}) — {fb.decision.reason}")
        if fb.explanation:
            box = st.success if fb.explanation["supported"] else st.warning
            box(fb.explanation["explanation"])
            show_sources(fb.explanation["source_chunk_ids"])
        for n in fb.notes:
            st.caption(n)
        st.divider()

    q = ctl.current()
    if q:
        st.subheader(f"Question · {q.topic}")
        st.caption(f"{q.purpose} question" + (" · ⚠ flagged for review: " + q.flag_reason if q.flagged else ""))
        choice = st.radio(q.prompt, OPTION_LETTERS, format_func=lambda L: f"{L}. {q.options[OPTION_LETTERS.index(L)]}",
                          index=None, key=f"radio_{q.question_id}")
        st.caption("Sources: " + "; ".join(cite(c) for c in q.source_chunk_ids))
        if st.button("Submit", type="primary", disabled=choice is None):
            with st.spinner("Choosing next step…"):
                ss.feedback = ctl.answer(choice)
            st.rerun()

# ------------------------------------------------------------------ 4. summary
if ctl.finished:
    st.divider()
    st.subheader("Practice summary")
    s = ctl.summary()
    c1, c2, c3 = st.columns(3)
    c1.metric("Questions answered", s["questions_answered"])
    c2.metric("Accuracy", f"{s['accuracy']:.0%}" if s["accuracy"] is not None else "—")
    c3.metric("Follow-up activities", len(s["activities"]))
    if s["review_topics"]:
        st.markdown("**Topics that may need more review** (based on this session only)")
        for t in s["review_topics"]:
            st.markdown(f"- **{t}** — " + "; ".join(s["review_sources"].get(t, [])))
    else:
        st.markdown("No topics currently flagged for review.")
    if s["activities"]:
        st.dataframe(pd.DataFrame(s["activities"])[["topic", "action", "policy", "reason"]], hide_index=True,
                     width="stretch")
    st.download_button("Download session JSON", json.dumps({"summary": s, "state": ctl.state.to_dict()}, indent=2),
                       file_name="coursepilot_session.json")

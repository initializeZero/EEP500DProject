"""Optional shared access code for a public deployment.

Set COURSEPILOT_ACCESS_CODE on the server (a Container Apps secret, or .env) to require it before the app
renders anything; leave it unset for local development. This is a light gate against strangers spending the
API account; prefer the platform's own sign-in (Azure Container Apps authentication) when it is available.
"""
from __future__ import annotations

import hmac
import os
import time

import streamlit as st

GRANTED = "_access_granted"


def access_code_configured() -> bool:
    return bool(os.environ.get("COURSEPILOT_ACCESS_CODE", "").strip())


def require_access_code() -> None:
    """Stop the script run until this browser session has entered the server's access code."""
    expected = os.environ.get("COURSEPILOT_ACCESS_CODE", "").strip()
    if not expected or st.session_state.get(GRANTED):
        return
    _, middle, _ = st.columns([1, 1.2, 1])
    with middle:
        st.markdown("### CoursePilot")
        st.caption("This deployment is private. Enter the access code you were given.")
        with st.form("access_code", clear_on_submit=True):
            code = st.text_input("Access code", type="password")
            submitted = st.form_submit_button("Enter", type="primary", width="stretch")
        if submitted:
            if hmac.compare_digest(code.strip().encode(), expected.encode()):
                st.session_state[GRANTED] = True
                st.rerun()
            time.sleep(1.5)   # slow down guessing
            st.error("That code is not right.")
    st.stop()

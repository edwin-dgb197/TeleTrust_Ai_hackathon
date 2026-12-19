"""Design tokens and reusable pieces. All data placed in HTML is escaped."""
from __future__ import annotations

from html import escape

import altair as alt
import pandas as pd
import streamlit as st

from model import BATCH_STATUS, label

TONES = {"good": ("#0f7b4f", "#e6f4ec"), "warn": ("#8a5a00", "#fdf1d6"), "bad": ("#b42318", "#fde8e6"),
         "info": ("#175cd3", "#e8f0fd"), "muted": ("#526070", "#eef1f4")}
COLORS = {"good": "#1a9e6a", "warn": "#d9940a", "bad": "#d64545", "info": "#2f6fd6", "muted": "#9aa5b1"}
ACCENT = "#0f6e84"

CSS = """
<style>
.block-container {padding-top: 2.2rem; padding-bottom: 3rem; max-width: 1400px;}
h1 {font-size: 1.45rem !important; font-weight: 650 !important; margin: 0 !important; padding: 0 !important;}
h2, h3 {font-size: 1.02rem !important; font-weight: 650 !important; padding-top: .4rem !important;}
.tt-sub {color: #5b6876; font-size: .86rem; margin: 2px 0 14px;}
.tt-kpis {display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 12px; margin: 4px 0 16px;}
.tt-card {background: #fff; border: 1px solid #e3e8ee; border-radius: 10px; padding: 12px 14px;
          box-shadow: 0 1px 2px rgba(16,24,40,.04);}
.tt-card .l {color: #5b6876; font-size: .76rem; font-weight: 600;}
.tt-card .v {font-size: 1.28rem; font-weight: 700; color: #1d2733; line-height: 1.35; overflow-wrap: anywhere;}
.tt-card .n {color: #6b7785; font-size: .75rem; margin-top: 3px;}
.tt-badge {display: inline-block; border-radius: 999px; padding: 1px 10px; font-size: .74rem; font-weight: 650;
           margin-right: 4px; white-space: nowrap;}
.tt-sec {background: #fff; border: 1px solid #e3e8ee; border-radius: 10px; padding: 10px 14px; margin-bottom: 8px;}
.tt-sec .l {color: #5b6876; font-size: .74rem; font-weight: 700; text-transform: uppercase; letter-spacing: .4px;}
.tt-sec .v {font-size: .9rem; color: #1d2733; overflow-wrap: anywhere;}
.tt-steps {display: flex; flex-wrap: wrap; gap: 8px; margin: 6px 0 14px;}
.tt-step {border: 1px solid #e3e8ee; border-radius: 8px; padding: 5px 12px; font-size: .8rem; background: #fff;
          color: #6b7785;}
.tt-step.done {border-color: #1a9e6a; color: #0f7b4f;}
.tt-step.now {border-color: #0f6e84; color: #fff; background: #0f6e84; font-weight: 650;}
section[data-testid="stSidebar"] {border-right: 1px solid #e3e8ee;}
@media (max-width: 640px) { .block-container {padding-top: 4.2rem;} }
@media (max-width: 1100px) {
  div[data-testid="stHorizontalBlock"] {flex-wrap: wrap;}
  div[data-testid="stColumn"] {min-width: min(100%, 320px);}
}
</style>
"""


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def badge(text: str, tone: str = "muted") -> str:
    fg, bg = TONES.get(tone, TONES["muted"])
    return f'<span class="tt-badge" style="color:{fg};background:{bg}">{escape(str(text))}</span>'


def status_badge(status: str) -> str:
    return badge(*label(BATCH_STATUS, status))


def html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def escape_text(value) -> str:
    return escape(str(value))


def kpis(cards: list[tuple]) -> None:
    """cards: (label, value, note_html, tooltip)."""
    html('<div class="tt-kpis">' + "".join(
        f'<div class="tt-card" title="{escape(str(tip))}"><div class="l">{escape(str(title))}</div>'
        f'<div class="v">{escape(str(value))}</div><div class="n">{note}</div></div>'
        for title, value, note, tip in cards) + "</div>")


def section(title: str, text: str) -> None:
    html(f'<div class="tt-sec"><div class="l">{escape(title)}</div><div class="v">{escape(str(text))}</div></div>')


def steps(names: list[str], current: int) -> None:
    html('<div class="tt-steps">' + "".join(
        f'<div class="tt-step {"done" if i < current else "now" if i == current else ""}">{i + 1}. {escape(n)}</div>'
        for i, n in enumerate(names)) + "</div>")


def table(rows: list[dict], columns: dict, empty: str, height: int | None = None) -> None:
    """columns: source key -> heading."""
    if not rows:
        st.info(empty)
        return
    frame = pd.DataFrame([{heading: row.get(key, "") for key, heading in columns.items()} for row in rows])
    st.dataframe(frame, hide_index=True, width="stretch", **({"height": height} if height else {}))


def paginate(rows: list, size: int, key: str) -> list:
    pages = max(1, (len(rows) + size - 1) // size)
    if pages == 1:
        return rows
    page = st.number_input(f"Page (of {pages})", 1, pages, 1, key=key)
    return rows[(page - 1) * size:page * size]


def chart(spec: alt.Chart, height: int = 240) -> None:
    st.altair_chart(spec.properties(height=height).configure_view(strokeWidth=0)
                    .configure_axis(labelColor="#5b6876", titleColor="#5b6876", gridColor="#eef1f4")
                    .configure_legend(orient="bottom", title=None, columns=2, labelLimit=240), width="stretch")

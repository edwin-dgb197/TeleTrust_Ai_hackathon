"""TeleTrust AI operations console: application shell, data loading and actions."""
import os
from datetime import datetime, timezone

import streamlit as st

import components as ui
import views_incidents as inc
import views_ops as ops
from backend import Backend

# (section, url, title, icon, renderer, subtitle)
PAGES = [
    ("Monitor", "overview", "Overview", ":material/dashboard:", ops.overview,
     "Is the data platform healthy, what needs attention, and what is the impact?"),
    ("Monitor", "incidents", "Incidents", ":material/warning:", inc.incidents,
     "Triage held batches and review the evidence."),
    ("Monitor", "quality", "Data Quality", ":material/rule:", ops.quality, "Rule results and quarantine."),
    ("Operate", "runs", "Pipeline Runs", ":material/play_circle:", ops.runs, "Job runs, stages, retries and failures."),
    ("Operate", "recovery", "Recovery", ":material/restart_alt:", inc.recovery,
     "Approval-gated, test-mode publication of valid records."),
    ("Govern", "audit", "Audit Trail", ":material/history:", inc.audit, "Who did what, and when."),
    ("Govern", "lineage", "Datasets and Lineage", ":material/account_tree:", ops.lineage,
     "Reconciliation from source to published test data."),
    ("Govern", "about", "About", ":material/info:", ops.about, "Scope and limits of this prototype."),
]


@st.cache_resource
def get_backend() -> Backend:
    from databricks.sdk import WorkspaceClient

    return Backend(WorkspaceClient(profile=os.environ.get("TELETRUST_PROFILE")),
                   os.environ["DATABRICKS_WAREHOUSE_ID"], os.environ["TELETRUST_CATALOG"],
                   os.environ["RECOVERY_JOB_ID"])


@st.cache_data(ttl=300, show_spinner="Loading from Databricks...")
def load(_backend: Backend, generation: int) -> tuple[dict, str]:
    """All views at once; pages filter in memory. Refresh bumps the generation."""
    names = ["batches", "incidents", "violations", "risk", "evidence", "approvals", "runs"]
    data = {name: _backend.read(name, limit=5000) for name in names}
    return data, datetime.now(timezone.utc).strftime("%H:%M:%S UTC")


def signed_in_user() -> str:
    """Databricks Apps sets the header. The fallback exists only for a local run outside Apps."""
    user = st.context.headers.get("X-Forwarded-Email", "")
    if not user and not os.environ.get("DATABRICKS_APP_NAME"):
        user = os.environ.get("TELETRUST_LOCAL_ACTOR", "")
    return user


class Context:
    def __init__(self, data: dict, actor: str):
        self.__dict__.update(data)
        self.actor = actor
        self.batch = "All batches"
        self.incident_page = None

    def queue(self, action: str, **kwargs) -> None:
        """Buttons only record intent; it runs once, after the next render has drawn every action button as disabled."""
        st.session_state.setdefault("pending_action", (action, kwargs))

    def select_incident(self, incident_id: str) -> None:
        st.session_state["incident_id"] = incident_id

    def open_incident(self, incident_id: str) -> None:
        self.select_incident(incident_id)
        st.session_state["go_incidents"] = True


def success_message(action: str, batch_id: str, result: dict) -> str:
    reference = result.get("approval_id", "")
    if action == "execute":
        return (f"Recovery executed for {batch_id}: {result.get('published')} valid records published in test mode. "
                "Quarantined records stay unpublished.")
    done = {"request": "requested", "approve": "approved", "reject": "rejected. Nothing was published"}[action]
    return f"Recovery for {batch_id} {done}. Audit reference {reference}."


def run_pending(backend: Backend, actor: str) -> None:
    action, kwargs = st.session_state["pending_action"]
    try:
        with st.spinner(f"Running {action}. This takes about a minute..."):
            result = backend.act(action, actor, **kwargs)
        st.session_state["flash"] = ("success", success_message(action, kwargs["batch_id"], result))
    except Exception as exc:  # show the reason; nothing is retried automatically
        st.session_state["flash"] = ("error", f"{action.capitalize()} failed: {exc}")
    finally:
        del st.session_state["pending_action"]
    st.session_state["last_recovery_batch"] = kwargs["batch_id"]
    refresh()
    st.rerun()


def refresh() -> None:
    st.session_state["generation"] = st.session_state.get("generation", 0) + 1
    load.clear()


def header(title: str, subtitle: str, ctx: Context, loaded_at: str, show_batch: bool) -> None:
    left, middle, right = st.columns([6, 2, 1], vertical_alignment="bottom")
    with left:
        st.title(title)
        ui.html(f"<div class='tt-sub'>TeleTrust AI / {title} · {subtitle}</div>")
    if show_batch:
        options = ["All batches"] + sorted({b["batch_id"] for b in ctx.batches}, reverse=True)
        current = st.session_state.get("batch", "All batches")
        ctx.batch = middle.selectbox("Batch", options, index=options.index(current) if current in options else 0)
        st.session_state["batch"] = ctx.batch
    right.button("Refresh", icon=":material/refresh:", on_click=refresh, width="stretch")
    st.caption(f"Data loaded {loaded_at}. Synthetic test data.")


def render(backend: Backend, url: str, ctx: Context | None = None, loaded_at: str = "") -> None:
    """Draw one page. Used by the navigation below and by the tests."""
    if ctx is None:
        data, loaded_at = load(backend, st.session_state.get("generation", 0))
        ctx = Context(data, signed_in_user())
    _, _, title, _, view, subtitle = next(p for p in PAGES if p[1] == url)
    header(title, subtitle, ctx, loaded_at, url != "about")
    if "pending_action" in st.session_state:
        st.info("Action in progress. This takes about a minute; buttons are disabled until it finishes.")
    if "flash" in st.session_state:
        kind, message = st.session_state.pop("flash")
        getattr(st, kind)(message)
    view(ctx)


def main(backend: Backend) -> None:
    st.set_page_config(page_title="TeleTrust AI", layout="wide", initial_sidebar_state="auto")
    ui.inject_css()
    actor = signed_in_user()
    pages, groups = {}, {}
    for section, url, title, icon, _, _ in PAGES:
        page = st.Page((lambda u: lambda: render(backend, u))(url), title=title, icon=icon, url_path=url,
                       default=url == "overview")
        pages[url] = page
        groups.setdefault(section, []).append(page)
    st.logo(os.path.join(os.path.dirname(__file__), "logo.svg"), size="large")
    current = st.navigation(groups)
    with st.sidebar:
        ui.html("<div class='tt-sub'>Data reliability console</div>")
        ui.html(f"<div class='tt-sub'>Signed in as<br><b>{ui.escape_text(actor or 'unknown (read only)')}</b></div>")
    if st.session_state.pop("go_incidents", False):
        st.session_state["batch"] = "All batches"
        st.switch_page(pages["incidents"])
    try:
        current.run()
    except (RuntimeError, OSError) as exc:
        st.error(f"Could not load data: {exc}")
        st.button("Retry", on_click=refresh)
    if "pending_action" in st.session_state:  # after the page is drawn, so its buttons show as disabled
        run_pending(backend, actor)


if __name__ == "__main__":
    main(get_backend())

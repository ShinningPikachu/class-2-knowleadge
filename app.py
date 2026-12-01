"""Entry point for the local subject library and lecture assistant."""

from __future__ import annotations

import warnings

# The macOS system Python is linked to LibreSSL. urllib3 emits a compatibility
# warning when imported indirectly by local-only clients, although this app only
# contacts Ollama over loopback HTTP. Future installs also pin urllib3 1.26 on
# Python 3.9; this exact filter keeps existing environments quiet until rebuilt.
warnings.filterwarnings(
    "ignore",
    message=r"urllib3 v2 only supports OpenSSL 1\.1\.1\+.*",
    module=r"urllib3(?:\.__init__)?",
)

import streamlit as st

from src.config import project_path
from src.jobs import JobManager
from src.library import LibraryStore
from src.ui.agent_page import render_agent
from src.ui.common import render_model_settings
from src.ui.jobs_page import render_jobs
from src.ui.lecture_page import render_lecture_processor
from src.ui.library_page import render_full_library_document, render_library
from src.ui.sharing_page import render_sharing
from src.ui.thesis_page import render_thesis_companion


st.set_page_config(page_title="Class Knowledge Library", page_icon="🎓", layout="wide")


@st.cache_resource
def _job_manager() -> JobManager:
    return JobManager(project_path())


library = LibraryStore(project_path("library"))
job_manager = _job_manager()
full_file_id = str(st.query_params.get("open_file", "")).strip()
if full_file_id:
    focus_locator = str(st.query_params.get("focus_locator", "")).strip()[:160]
    focus_text = str(st.query_params.get("focus_text", "")).strip()[:1_200]
    render_full_library_document(
        library,
        job_manager,
        full_file_id,
        focus_locator=focus_locator,
        focus_text=focus_text,
    )
    st.stop()

workspace_options = ["Library", "Thesis Companion", "Agent", "Lecture Notes", "Job Queue", "Share"]
requested_workspace = st.session_state.pop("requested_workspace", "")
if requested_workspace in workspace_options:
    st.session_state["workspace_selector"] = requested_workspace
with st.sidebar:
    st.title("Class Knowledge")
    workspace = st.radio("Workspace", workspace_options, key="workspace_selector")
    job_counts = job_manager.counts()
    st.caption(
        f"Queue: {job_counts['queued']} planned · "
        f"{job_counts['running'] + job_counts['waiting']} active · "
        f"{job_counts['deferred']} later"
    )

if workspace == "Library":
    render_library(library, job_manager)
elif workspace == "Thesis Companion":
    render_thesis_companion(library, job_manager)
elif workspace == "Job Queue":
    render_jobs(job_manager)
elif workspace == "Share":
    render_sharing(library, project_path())
else:
    model_config = render_model_settings(workspace)
    if workspace == "Agent":
        render_agent(library, model_config, job_manager)
    else:
        render_lecture_processor(library, model_config, job_manager)

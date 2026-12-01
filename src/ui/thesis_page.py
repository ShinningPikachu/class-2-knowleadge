"""Thesis Companion browser workspace using the same snapshots as the native app."""

from dataclasses import replace
import base64
import hashlib
from pathlib import Path
import tempfile

import streamlit as st
import streamlit.components.v1 as components

from ..codex_agent import CodexLibraryAgent
from ..config import PipelineConfig, project_path
from ..dsh_agent import DshLibraryAgent
from ..library import LibraryStore
from ..library_agent import LibraryAgent
from ..thesis_companion import ThesisCompanion, explain_document
from .library_page import _render_voice_narration

_reader = components.declare_component("thesis_companion_reader", path=str(Path(__file__).parent / "components" / "companion_reader"))


@st.cache_resource
def _store(root: str) -> ThesisCompanion:
    return ThesisCompanion(Path(root) / "runs" / "thesis_companion")


@st.cache_data(show_spinner=False, max_entries=12)
def _page_data(path: str, page: int):
    import fitz
    with fitz.open(path) as pdf:
        current = pdf[page - 1]
        return {
            "width": current.rect.width, "height": current.rect.height,
            "words": [list(word[:5]) for word in current.get_text("words")],
            "image": base64.b64encode(current.get_pixmap(matrix=fitz.Matrix(1.5, 1.5), alpha=False).tobytes("png")).decode(),
        }


def _add_document(workspace, document):
    if not any(item.id == document.id for item in workspace["documents"]):
        workspace["documents"].append(document)
    workspace["sessions"].setdefault(document.id, {"messages": [], "selection": "", "event": None})
    workspace["active"] = document.id


def _close_document(document_id):
    workspace = st.session_state["companion"]
    workspace["documents"] = [item for item in workspace["documents"] if item.id != document_id]
    workspace["sessions"].pop(document_id, None)
    workspace["active"] = workspace["documents"][-1].id if workspace["documents"] else None
    for prefix in ("companion_page", "companion_zoom", "companion_question"):
        st.session_state.pop(f"{prefix}_{document_id}", None)


def _render_history(store, workspace):
    try:
        history = store.recent()
    except Exception as exc:
        st.error(f"Could not load recent files: {exc}")
        return
    with st.expander("Recent files", expanded=not workspace["documents"] and bool(history)):
        if not history:
            st.caption("Documents you open here are saved in recent history on this computer.")
            return
        query = st.text_input("Search recent files", key="companion_history_search")
        matches = [item for item in history if not query or query.casefold() in f"{item.name} {item.location}".casefold()]
        lookup = {item.id: item for item in matches}
        chosen = st.selectbox("Previously opened file", [None] + [item.id for item in matches], key="companion_recent_file",
                              format_func=lambda value: f"{lookup[value].name} · {lookup[value].location}" if value in lookup else "Choose a recent file…")
        entry = lookup.get(chosen)
        if entry:
            from datetime import datetime
            opened = datetime.fromtimestamp(entry.opened_at).astimezone().strftime("%d %b %Y, %H:%M")
            pages_label = "1 page" if entry.page_count == 1 else f"{entry.page_count} pages"
            st.caption(f"Last opened {opened} · {pages_label}")
            if not entry.available:
                st.caption("This file is unavailable. Choose the original file again.")
        reopen, remove, clear = st.columns(3)
        if reopen.button("Open recent file", disabled=entry is None or not entry.available):
            try:
                _add_document(workspace, store.reopen(entry.id, PipelineConfig()))
            except Exception as exc:
                st.error(str(exc))
        if remove.button("Remove from history", disabled=entry is None):
            store.forget(entry.id)
            st.rerun()
        if clear.button("Clear history", help="Remove recent entries. Document files are kept."):
            store.forget()
            st.rerun()


def render_thesis_companion(library: LibraryStore, manager) -> None:
    st.title("Thesis Companion")
    st.caption("Read closely. Understand in context.")
    store = _store(str(project_path()))
    workspace = st.session_state.setdefault("companion", {})
    workspace.setdefault("documents", [])
    workspace.setdefault("sessions", {})
    workspace.setdefault("uploads", set())
    workspace.setdefault("active", None)
    # The uploader stays at the top even with no open document. Drops open
    # automatically, and additional uploads add tabs rather than replacing them.
    dropped = st.file_uploader("Drop PDF or PowerPoint files here, or choose files", type=["pdf", "ppt", "pptx"],
                               accept_multiple_files=True, key="companion_upload")
    signatures = {hashlib.sha256(upload.name.encode() + upload.getvalue()).hexdigest() for upload in dropped}
    workspace["uploads"].intersection_update(signatures)
    for upload in dropped:
        signature = hashlib.sha256(upload.name.encode() + upload.getvalue()).hexdigest()
        if signature in workspace["uploads"]:
            continue
        try:
            with st.spinner(f"Preparing {upload.name}…"):
                with tempfile.TemporaryDirectory() as temporary:
                    path = Path(temporary) / Path(upload.name).name
                    path.write_bytes(upload.getvalue())
                    document = store.open(path, PipelineConfig(), name=upload.name, location="Uploaded file")
                _add_document(workspace, document)
                workspace["uploads"].add(signature)
        except Exception as exc:
            st.error(f"{upload.name}: {exc}")
    _render_history(store, workspace)
    with st.expander("Browse lecture folders", expanded=not workspace["documents"]):
        subjects = library.list_subjects()
        subject_lookup = {item.id: item.name for item in subjects}
        current_subject = st.session_state.get("library_open_subject")
        if "companion_subject" not in st.session_state and current_subject in subject_lookup:
            st.session_state["companion_subject"] = current_subject
        subject_id = st.selectbox("Subject", [None] + [item.id for item in subjects], key="companion_subject",
                                  format_func=lambda value: subject_lookup.get(value, "Choose a subject…"))
        folders = library.list_folders(subject_id) if subject_id else []
        folder_lookup = {item.id: item.name for item in folders}
        folder_key = f"companion_folder_{subject_id}"
        current_folder = st.session_state.get(f"library_browse_folder_{subject_id}")
        if folder_key not in st.session_state and current_folder in folder_lookup:
            st.session_state[folder_key] = current_folder
        folder_id = st.selectbox("Lecture folder", [None, "subject-root"] + [item.id for item in folders],
                                 key=folder_key, disabled=subject_id is None,
                                 format_func=lambda value: "Choose a lecture folder…" if value is None else (
                                     "Subject files" if value == "subject-root" else folder_lookup[value]))
        files = [doc for doc in library.list_documents(subject_id)
                 if doc.folder_id == (None if folder_id == "subject-root" else folder_id)
                 and doc.stored_path.suffix.lower() in {".pdf", ".ppt", ".pptx"}] if subject_id and folder_id else []
        file_lookup = {doc.id: doc.original_name for doc in files}
        chosen = st.selectbox("File", [None] + [doc.id for doc in files],
                              key=f"companion_file_{subject_id}_{folder_id}", disabled=folder_id is None,
                              format_func=lambda value: file_lookup.get(value, "Choose a file…"))
        if subject_id and folder_id and not files:
            st.caption("No PDF or PowerPoint files in this folder.")
        if st.button("Open lecture document", disabled=chosen is None):
            try:
                source = next(doc for doc in files if doc.id == chosen)
                with st.spinner("Preparing your document…"):
                    _add_document(workspace, store.open(source.stored_path, PipelineConfig(), name=source.original_name,
                                                        location=f"{source.subject_name} / {source.folder_name or 'Subject files'}"))
            except Exception as exc:
                st.error(str(exc))
    if not workspace["documents"]:
        st.info("Drop files above to open them, or browse Subject → Lecture folder → File.")
        return
    documents = workspace["documents"]
    # Streamlit 1.50 renders each tab separately; every document keeps its own
    # widgets and conversation, so switching files never resets reading state.
    labels = [f"{index + 1} · {document.name}" for index, document in enumerate(documents)]
    active = next((index for index, item in enumerate(documents) if item.id == workspace["active"]), 0)
    tabs = st.tabs(labels, default=labels[active])
    for tab, document in zip(tabs, documents):
        with tab:
            _render_document(document, workspace["sessions"][document.id], manager)


def _render_document(document, state, manager):
    pending_page = state.pop("pending_page", None)
    if pending_page is not None:
        st.session_state[f"companion_page_{document.id}"] = pending_page
    title, close = st.columns([8, 1])
    title.subheader(document.name)
    close.button("Close", key=f"companion_close_{document.id}", on_click=_close_document, args=(document.id,))
    if document.notice:
        st.info(document.notice)
    left, right = st.columns([1.7, 1], gap="large")
    with left:
        navigation, magnification = st.columns(2)
        with navigation:
            page_widget_key = f"companion_page_{document.id}"
            st.session_state.setdefault(page_widget_key, 1)
            page = st.number_input("Page", 1, len(document.pages), value=None, key=page_widget_key) or 1
        with magnification:
            zoom = st.select_slider("Zoom", [50, 75, 100, 125, 150, 200, 300], value=100, key=f"companion_zoom_{document.id}")
        page_key = (document.id, page)
        if state.get("page_key") != page_key:
            state.update(page_key=page_key, selection="", event=None)
        st.caption("Scroll up or down over the page to turn pages. Zoomed pages scroll to their edge first.")
        event = _reader(document_id=document.id, number=page, count=len(document.pages), zoom=zoom / 100,
                        text=document.pages[page - 1].text, **_page_data(document.pdf_path, page),
                        key=f"companion_reader_{document.id}_{page}", default=None)
        if event and event.get("action") == "page":
            handled = state.setdefault("navigation_events", set())
            if event.get("nonce") not in handled:
                handled.add(event.get("nonce"))
                target = event.get("page")
                if isinstance(target, int) and 1 <= target <= len(document.pages) and target != page:
                    state["pending_page"] = target
                    st.rerun()
        elif event and event.get("nonce") != state["event"]:
            state.update(selection=str(event.get("text", "")), event=event.get("nonce"))
        spoken = state["selection"] or document.pages[page - 1].text
        _render_voice_narration(spoken, key=f"companion_voice_{document.id}_{page}", button_label="Read selection aloud" if state["selection"] else "Read page aloud")
    with right:
        st.markdown("**Understand this document**")
        provider = st.selectbox("Provider", ["Local Ollama", "Codex", "DeepSeek Harness"], key=f"companion_provider_{document.id}")
        config = PipelineConfig()
        if provider == "Codex":
            config = replace(config, agent_provider="codex", codex_model=st.text_input("Codex model (blank uses account default)", key=f"companion_codex_model_{document.id}"),
                             codex_reasoning_effort=st.selectbox("Reasoning", ["low", "medium", "high", "xhigh"], index=1, key=f"companion_effort_{document.id}"))
            st.caption("Selected text and document excerpts are sent through your signed-in Codex account.")
        elif provider == "DeepSeek Harness":
            config = replace(config, agent_provider="dsh")
            st.caption("Uses the model selected in Harness. Open Harness with the Class Knowledge plugin enabled.")
        else:
            config = replace(config, llm_model=st.text_input("Local model", config.llm_model, key=f"companion_local_model_{document.id}"))
        if state["selection"]:
            st.info(state["selection"][:1200])
            if st.button("Clear selected passage", key=f"companion_clear_{document.id}"):
                state["selection"] = ""
                st.rerun()
        else:
            st.caption("Highlight a passage on the left and click Use selected passage, or ask about the current page.")
        with st.container(height=350, border=False):
            for message in state["messages"]:
                with st.chat_message(message["role"]):
                    st.markdown(message["text"])
                    if message.get("sources"):
                        with st.expander("Document sources"):
                            for item in message["sources"]:
                                st.caption(f"[{item['marker']}] {item['citation']}")
                                st.write(item["text"])
        question = st.text_area("Ask about the selection or document", key=f"companion_question_{document.id}", height=90)
        simple, ask = st.columns(2)
        explain = simple.button("Explain simply", key=f"companion_explain_{document.id}", use_container_width=True)
        send = ask.button("Ask", key=f"companion_ask_{document.id}", disabled=not question.strip(), type="primary", use_container_width=True)
        if explain or send:
            request = "Explain this passage or page in simple language in the context of the document." if explain else question
            try:
                config.validate()
                if config.agent_provider == "codex":
                    agent = CodexLibraryAgent(config)
                elif config.agent_provider == "dsh":
                    agent = DshLibraryAgent(config)
                else:
                    agent = LibraryAgent(config, chat_guard=lambda: manager.agent_qwen_slot(config))
                with st.spinner("Reading document context…"):
                    reply = explain_document(agent, document, page, state["selection"], request, config)
                passage = f"“{state['selection']}”\n\n" if state["selection"] else ""
                state["messages"].extend([
                    {"role": "user", "text": f"Page {page} · {provider}\n\n{passage}{request}"},
                    {"role": "assistant", "text": reply["answer"], "sources": reply["sources"]},
                ])
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

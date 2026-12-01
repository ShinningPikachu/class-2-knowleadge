"""Exercise hierarchy browsing and independent document tabs without live models."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import fitz
import streamlit as st
from streamlit.testing.v1 import AppTest

from src.library import LibraryStore


class ThesisBrowserTest(unittest.TestCase):
    def setUp(self):
        st.cache_resource.clear()
        self.addCleanup(st.cache_resource.clear)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.library = LibraryStore(self.root / "library")
        self.subject = self.library.create_subject("Research methods")
        self.folder = self.library.create_folder(self.subject.id, "Lecture 01")
        self.other_folder = self.library.create_folder(self.subject.id, "Lecture 02")
        self.other_subject = self.library.create_subject("Linguistics")
        self.first = self.add_pdf(self.subject, self.folder, "Research.pdf", "The hypothesis predicts measurable observations.")
        self.second = self.add_pdf(self.subject, self.other_folder, "Methods.pdf", "Compare the observations with the hypothesis.")
        self.foreign = self.add_pdf(self.other_subject, None, "Languages.pdf", "This file belongs to another subject.")
        for target in ("src.config.project_path", "src.ui.thesis_page.project_path"):
            patcher = patch(target, side_effect=lambda *parts: self.root.joinpath(*parts))
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch("src.jobs.JobManager.start")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30).run()
        self.app.radio(key="workspace_selector").set_value("Thesis Companion").run()

    def add_pdf(self, subject, folder, name, text):
        with fitz.open() as pdf:
            for page in range(2):
                pdf.new_page().insert_text((50, 50), f"{text} Page {page + 1}.")
            return self.library.add_document_bytes(subject.id, name, pdf.tobytes(), folder_id=folder.id if folder else None)

    def selector(self, label):
        return next(item for item in self.app.selectbox if item.label == label)

    def open(self, folder, document):
        self.selector("Subject").set_value(self.subject.id).run()
        self.selector("Lecture folder").set_value(folder.id).run()
        self.selector("File").set_value(document.id).run()
        next(item for item in self.app.button if item.label == "Open lecture document").click().run()
        self.assertFalse(list(self.app.exception))

    def test_only_selected_subject_and_lecture_folder_are_listed(self):
        self.assertEqual(self.selector("File").options, ["Choose a file…"])
        self.selector("Subject").set_value(self.subject.id).run()
        self.assertEqual(self.selector("File").options, ["Choose a file…"])
        self.selector("Lecture folder").set_value(self.folder.id).run()
        self.assertEqual(self.selector("File").options, ["Choose a file…", "Research.pdf"])
        self.selector("Lecture folder").set_value(self.other_folder.id).run()
        self.assertEqual(self.selector("File").options, ["Choose a file…", "Methods.pdf"])
        self.selector("Subject").set_value(self.other_subject.id).run()
        self.assertEqual(self.selector("File").options, ["Choose a file…"])
        self.selector("Lecture folder").set_value("subject-root").run()
        self.assertEqual(self.selector("File").options, ["Choose a file…", "Languages.pdf"])

    def test_open_library_pdf_and_ask_each_provider(self):
        self.open(self.folder, self.first)
        for provider, target in (
            ("Local Ollama", "src.ui.thesis_page.LibraryAgent.answer"),
            ("Codex", "src.ui.thesis_page.CodexLibraryAgent.answer"),
            ("DeepSeek Harness", "src.ui.thesis_page.DshLibraryAgent.answer"),
        ):
            self.selector("Provider").set_value(provider).run()
            with patch(target, return_value="The hypothesis predicts observations [S1].") as answer:
                next(item for item in self.app.button if item.label == "Explain simply").click().run()
            self.assertFalse(list(self.app.exception))
            self.assertEqual(answer.call_count, 1)
            self.assertTrue(all(source.document_name == "Research.pdf" for source in answer.call_args.args[1]))

    def test_recent_files_reopen_in_fresh_session_after_original_is_deleted(self):
        self.open(self.folder, self.first)
        document_id = self.app.session_state["companion"]["documents"][0].id
        self.first.stored_path.unlink()
        self.app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30).run()
        self.app.radio(key="workspace_selector").set_value("Thesis Companion").run()
        self.assertFalse(list(self.app.exception))
        recent = self.selector("Previously opened file")
        self.assertTrue(any("Research.pdf" in option and "Lecture 01" in option for option in recent.options))
        recent.set_value(document_id).run()
        next(item for item in self.app.button if item.label == "Open recent file").click().run()
        self.assertFalse(list(self.app.exception))
        self.assertEqual(self.app.session_state["companion"]["documents"][0].name, "Research.pdf")
        next(item for item in self.app.button if item.label == "Clear history").click().run()
        self.assertFalse(list(self.app.exception))
        self.assertEqual(len(self.app.tabs), 1)
        self.assertTrue(any("saved in recent history" in item.value for item in self.app.caption))

    def test_scroll_navigation_updates_page_once_and_rejects_out_of_range(self):
        self.open(self.folder, self.first)
        document_id = self.app.session_state["companion"]["documents"][0].id
        event = {"action": "page", "page": 2, "nonce": 101}
        with patch("src.ui.thesis_page._reader", return_value=event):
            self.app.run()
            self.assertFalse(list(self.app.exception))
            self.assertEqual(self.app.number_input(key=f"companion_page_{document_id}").value, 2)
            self.assertFalse(any("default value" in item.value for item in self.app.warning))
            self.app.run()
            self.assertEqual(self.app.number_input(key=f"companion_page_{document_id}").value, 2)
        with patch("src.ui.thesis_page._reader", return_value={"action": "page", "page": 0, "nonce": 102}):
            self.app.run()
            self.assertEqual(self.app.number_input(key=f"companion_page_{document_id}").value, 2)
        with patch("src.ui.thesis_page._reader", return_value={"action": "page", "page": 1, "nonce": 103}):
            self.app.run()
            self.assertFalse(list(self.app.exception))
            self.assertEqual(self.app.number_input(key=f"companion_page_{document_id}").value, 1)

    def test_multiple_tabs_keep_independent_pages_and_conversations(self):
        self.open(self.folder, self.first)
        first_id = self.app.session_state["companion"]["documents"][0].id
        self.app.number_input(key=f"companion_page_{first_id}").set_value(2).run()
        with patch("src.ui.thesis_page.LibraryAgent.answer", return_value="Research explanation [S1]."):
            self.app.button(key=f"companion_explain_{first_id}").click().run()
        self.open(self.other_folder, self.second)
        documents = self.app.session_state["companion"]["documents"]
        self.assertEqual(len(documents), 2)
        self.assertEqual([tab.label for tab in self.app.tabs], ["1 · Research.pdf", "2 · Methods.pdf"])
        self.assertEqual(self.app.number_input(key=f"companion_page_{first_id}").value, 2)
        sessions = self.app.session_state["companion"]["sessions"]
        self.assertEqual(len(sessions[first_id]["messages"]), 2)
        self.assertEqual(sessions[documents[1].id]["messages"], [])
        # Reopening an already open file activates it without adding a duplicate.
        self.open(self.folder, self.first)
        self.assertEqual(len(self.app.tabs), 2)
        self.app.button(key=f"companion_close_{first_id}").click().run()
        self.assertEqual(len(self.app.tabs), 1)
        self.assertEqual(self.app.session_state["companion"]["documents"][0].name, "Methods.pdf")
        self.assertFalse(list(self.app.exception))

"""Reader snapshots, conversions, and file-scoped explanation grounding."""

from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import fitz

from src.config import PipelineConfig
from src.native_backend import NativeBackend
from src.thesis_companion import CompanionDocument, CompanionPage, ThesisCompanion, document_context


class ThesisCompanionTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.reader = ThesisCompanion(self.root / "cache")
        self.config = PipelineConfig(enable_ocr=False)

    def make_pdf(self, name="paper.pdf", texts=("Research question and theoretical framework.", "The result follows from the research design.")):
        path = self.root / name
        with fitz.open() as pdf:
            for text in texts:
                pdf.new_page().insert_text((50, 50), text)
            pdf.save(path)
        return path

    def test_pdf_snapshot_survives_source_removal_and_reuses_identical_bytes(self):
        path = self.make_pdf()
        document = self.reader.open(path, self.config)
        again = self.reader.open(path, self.config, name="Lecture.pdf")
        self.assertEqual(document.id, again.id)
        self.assertEqual(again.name, "Lecture.pdf")
        path.unlink()
        self.assertTrue(Path(document.pdf_path).is_file())
        self.assertEqual(len(document.pages), 2)
        self.assertIn("research design", document.pages[1].text)
        with fitz.open(document.pdf_path) as snapshot:
            self.assertEqual(snapshot.page_count, 2)
        self.assertFalse(list(self.reader.cache_root.glob("opening-*")))

    def test_modifying_source_prepares_new_snapshot(self):
        path = self.make_pdf()
        first = self.reader.open(path, self.config)
        path.unlink()
        self.make_pdf(texts=("A different document.",))
        second = self.reader.open(path, self.config)
        self.assertNotEqual(first.id, second.id)
        self.assertEqual(len(self.reader.get(first.id).pages), 2)

    def test_pptx_is_readable_without_libreoffice_including_speaker_notes(self):
        from pptx import Presentation
        deck = Presentation()
        slide = deck.slides.add_slide(deck.slide_layouts[1])
        slide.shapes.title.text = "Research methods"
        slide.placeholders[1].text = "Compare the observations with the hypothesis."
        slide.notes_slide.notes_text_frame.text = "Control the variables."
        source = self.root / "lecture.pptx"
        deck.save(source)
        with patch("src.pdf_processor.PDFProcessor._render_powerpoint_previews", return_value={}):
            document = self.reader.open(source, self.config)
        self.assertIn("Text layout preview", document.notice)
        self.assertIn("Control the variables", document.pages[0].text)
        with fitz.open(document.pdf_path) as pdf:
            self.assertIn("Research methods", pdf[0].get_text())

    def test_scan_without_ocr_is_viewable_but_has_explicit_readability_notice(self):
        document = self.reader.open(self.make_pdf(texts=("",)), self.config)
        self.assertIn("No readable text", document.notice)
        with self.assertRaisesRegex(ValueError, "no readable text"):
            document_context(document, 1, "", "Explain this")

    def test_selection_and_relevant_other_pages_fit_in_bounded_file_context(self):
        selection = "This selected passage is at the end of a long page."
        document = CompanionDocument("a" * 64, "Paper.pdf", "unused", [
            CompanionPage(1, "Introduction. " * 1000 + selection + " Supporting detail."),
            CompanionPage(2, "Unrelated discussions."),
            CompanionPage(3, "The selected passage supports the methods described here."),
        ])
        sources = document_context(document, 1, selection, "Explain the selected passage and methods", budget=8000)
        self.assertEqual(sources[0].text, selection)
        self.assertIn("Supporting detail", sources[1].text)
        self.assertTrue(any(source.locator == "page 3" for source in sources))
        self.assertLessEqual(sum(len(source.text) for source in sources), 8000)
        self.assertTrue(all(source.document_id == document.id for source in sources))

    def test_rejects_bad_pages_long_selections_and_invalid_cache_ids(self):
        document = self.reader.open(self.make_pdf(), self.config)
        for page in (0, 3):
            with self.assertRaisesRegex(ValueError, "valid document page"):
                document_context(document, page, "", "Explain")
        with self.assertRaisesRegex(ValueError, "shorter passage"):
            document_context(document, 1, "a" * 6001, "Explain")
        with self.assertRaisesRegex(ValueError, "Invalid"):
            self.reader.get("../paper.pdf")
        with self.assertRaisesRegex(ValueError, "PDF, PPTX, or PPT"):
            self.reader.open(self.root / "source.txt", self.config)

    def test_failed_conversion_leaves_no_partial_snapshot(self):
        path = self.root / "broken.ppt"
        path.write_bytes(b"not a presentation")
        with patch("src.pdf_processor.PDFProcessor.process", side_effect=ValueError("conversion failed")):
            with self.assertRaisesRegex(ValueError, "conversion failed"):
                self.reader.open(path, self.config)
        self.assertEqual(list(self.reader.cache_root.iterdir()), [])

    def test_history_survives_restart_and_reopens_a_deleted_original(self):
        source = self.make_pdf()
        document = self.reader.open(source, self.config, name="Thesis.pdf", location="Research / Lecture 01")
        source.unlink()
        restarted = ThesisCompanion(self.reader.cache_root)
        history = restarted.recent()
        self.assertEqual(len(history), 1)
        self.assertEqual((history[0].name, history[0].location, history[0].page_count), ("Thesis.pdf", "Research / Lecture 01", 2))
        self.assertTrue(history[0].available)
        reopened = restarted.reopen(document.id, self.config)
        self.assertEqual(reopened.name, "Thesis.pdf")
        self.assertEqual(reopened.pages, document.pages)

    def test_reopening_updates_recency_without_duplicate_entries(self):
        first = self.reader.open(self.make_pdf("first.pdf"), self.config)
        second = self.reader.open(self.make_pdf("second.pdf", texts=("Different evidence.",)), self.config)
        self.assertEqual([entry.id for entry in self.reader.recent()], [second.id, first.id])
        self.reader.reopen(first.id, self.config)
        self.assertEqual([entry.id for entry in self.reader.recent()], [first.id, second.id])
        self.reader.open(self.root / "first.pdf", self.config, name="Renamed.pdf")
        self.assertEqual(len(self.reader.recent()), 2)
        self.assertEqual(self.reader.recent()[0].name, "Renamed.pdf")

    def test_forgetting_history_keeps_files_and_does_not_restore_removed_entries(self):
        first = self.reader.open(self.make_pdf(), self.config)
        self.reader.forget(first.id)
        self.assertEqual(ThesisCompanion(self.reader.cache_root).recent(), [])
        self.assertTrue(Path(first.pdf_path).is_file())
        self.reader.open(self.root / "paper.pdf", self.config)
        self.reader.forget()
        self.assertEqual(ThesisCompanion(self.reader.cache_root).recent(), [])
        self.assertTrue(Path(first.pdf_path).is_file())

    def test_old_snapshots_are_recovered_once_using_the_document_title(self):
        import json
        import shutil
        folder = self.reader.cache_root / ("a" * 64)
        folder.mkdir(parents=True)
        shutil.copyfile(self.make_pdf(), folder / "source.pdf")
        (folder / "document.json").write_text(json.dumps({
            "pdf": "source.pdf", "pages": [{"number": 1, "text": "Earlier research paper"}], "notice": "",
        }))
        history = self.reader.recent()
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0].name, "Earlier research paper.pdf")
        self.reader.forget()
        self.assertEqual(ThesisCompanion(self.reader.cache_root).recent(), [])

    def test_history_falls_back_to_original_when_snapshot_is_missing(self):
        import shutil
        source = self.make_pdf()
        document = self.reader.open(source, self.config)
        shutil.rmtree(self.reader.cache_root / document.id)
        self.assertTrue(self.reader.recent()[0].available)
        restored = self.reader.reopen(document.id, self.config)
        self.assertTrue(Path(restored.pdf_path).is_file())
        shutil.rmtree(self.reader.cache_root / document.id)
        source.unlink()
        self.assertFalse(self.reader.recent()[0].available)
        with self.assertRaisesRegex(ValueError, "no longer available"):
            self.reader.reopen(document.id, self.config)

    def test_two_instances_record_concurrent_visits_without_losing_history(self):
        from concurrent.futures import ThreadPoolExecutor
        first = self.reader.open(self.make_pdf(), self.config)
        second = self.reader.open(self.make_pdf("other.pdf", texts=("Other evidence.",)), self.config)
        readers = [ThesisCompanion(self.reader.cache_root), ThesisCompanion(self.reader.cache_root)]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda pair: pair[0].reopen(pair[1], self.config), zip(readers, [first.id, second.id])))
        self.assertEqual({item.id for item in results}, {first.id, second.id})
        self.assertEqual({item.id for item in self.reader.recent()}, {first.id, second.id})

    def test_native_history_routes_reopen_by_identifier_and_forget_metadata(self):
        document = self.reader.open(self.make_pdf(), self.config)
        backend = NativeBackend.__new__(NativeBackend)
        backend.config = self.config
        backend.companion = self.reader
        self.assertEqual(backend.dispatch("companion.history", {})[0]["id"], document.id)
        reopened = backend.dispatch("companion.reopen", {"id": document.id})
        self.assertEqual(reopened["name"], document.name)
        self.assertEqual(backend.dispatch("companion.forget", {"id": document.id}), [])
        self.assertTrue(Path(document.pdf_path).is_file())

    def test_native_routes_each_provider_without_library_search_or_write_planner(self):
        document = self.reader.open(self.make_pdf(), self.config)
        backend = NativeBackend.__new__(NativeBackend)
        backend.config = self.config
        backend.companion = self.reader
        backend.library = Mock()
        agent = Mock()
        agent.answer.return_value = "The research design supports this claim [S1]."
        backend._configured_agent = Mock(return_value=agent)
        for provider in ("ollama", "codex", "dsh"):
            reply = backend.dispatch("companion.ask", {
                "id": document.id, "name": document.name, "page": 2,
                "selection": "research design", "question": "Explain this",
                "config": {"agent_provider": provider},
            })
            self.assertIn("[S1]", reply["answer"])
            self.assertIn("page 2", reply["sources"][0]["citation"])
            self.assertEqual(backend._configured_agent.call_args.args[0].agent_provider, provider)
            agent.plan.assert_not_called()
            backend.library.search_documents.assert_not_called()

    def test_native_open_resolves_library_document_original_name(self):
        path = self.make_pdf()
        backend = NativeBackend.__new__(NativeBackend)
        backend.config = self.config
        backend.companion = self.reader
        backend.library = Mock()
        backend.library.get_document.return_value = Mock(stored_path=path, original_name="Thesis.pdf")
        response = backend.dispatch("companion.open", {"document_id": "library-id"})
        self.assertEqual(response["name"], "Thesis.pdf")
        backend.library.get_document.assert_called_once_with("library-id")


if __name__ == "__main__":
    unittest.main()

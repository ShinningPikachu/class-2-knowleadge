"""Dependency-free tests for deterministic lecture-pipeline helpers."""

from __future__ import annotations

from contextlib import contextmanager
import json
import sys
import tempfile
import threading
import unittest
import warnings
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.alignment import AlignmentError, SlideAligner  # noqa: E402
from src.agent import LectureAgent  # noqa: E402
from src.audio_processor import AudioProcessingError, AudioProcessor  # noqa: E402
from src.config import PipelineConfig  # noqa: E402
from src.embeddings import OllamaEmbedder, build_source_documents, chunk_text  # noqa: E402
from src.pipeline import LecturePipeline  # noqa: E402
from src.task_control import TaskControlSignal  # noqa: E402
from src.utils import safe_filename, seconds_to_timestamp  # noqa: E402
from src.quality import (  # noqa: E402
    QualityGateError,
    validate_evidence_quality,
    validate_final_notes,
    validate_slide_summaries,
)


class CoreHelpersTest(unittest.TestCase):
    def test_recording_and_slide_extraction_start_together(self) -> None:
        barrier = threading.Barrier(2)

        class FakeEmbedder:
            def __init__(self, *_args: object) -> None:
                pass

            def verify_local_models(self) -> None:
                pass

        class FakeAudioProcessor:
            def __init__(self, *_args: object) -> None:
                pass

            def transcribe(self, *_args: object, **_kwargs: object) -> dict[str, object]:
                barrier.wait(timeout=1)
                return {"metadata": {}, "segments": [], "paragraphs": []}

        class FakePDFProcessor:
            def __init__(self, *_args: object) -> None:
                pass

            def process(self, *_args: object) -> dict[str, object]:
                barrier.wait(timeout=1)
                return {
                    "slides": [
                        {"slide": 1, "title": "Queues", "content": "FIFO", "notes": "", "visual_text": []}
                    ]
                }

        class FakeAligner:
            def __init__(self, *_args: object) -> None:
                pass

            def align(self, *_args: object) -> dict[str, object]:
                return {"slides": [{"slide": 1, "paragraphs": []}], "paragraph_alignment": []}

        class FakeRag:
            def __init__(self, *_args: object) -> None:
                pass

            def index(self, *_args: object) -> int:
                return 1

        class FakeAgent:
            def __init__(self, *_args: object, **_kwargs: object) -> None:
                pass

            def generate_lecture_notes(self, *_args: object, **kwargs: object) -> str:
                Path(str(kwargs["slide_summaries_path"])).write_text(
                    json.dumps({"slides": [{"slide": 1, "title": "Queues", "summary": "FIFO queues."}]}),
                    encoding="utf-8",
                )
                return "# Notes\n\nGrounded summary."

            def generate_lecture_summary(self, *_args: object, **_kwargs: object) -> str:
                return "# Queues — General Summary\n\nQueues process items in FIFO order.\n"

        def write_markdown(_notes: str, path: Path) -> Path:
            path.write_text("# Notes\n", encoding="utf-8")
            return path

        def write_pdf(_notes: str, path: Path) -> Path:
            path.write_bytes(b"notes")
            return path

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            recording = root / "recording.m4a"
            slides = root / "slides.pdf"
            recording.write_bytes(b"recording")
            slides.write_bytes(b"slides")
            pipeline = LecturePipeline(
                PipelineConfig(enable_transcript_cleanup=False),
                project_root=root,
            )
            with patch("src.pipeline.OllamaEmbedder", FakeEmbedder), patch(
                "src.pipeline.AudioProcessor", FakeAudioProcessor
            ), patch("src.pipeline.PDFProcessor", FakePDFProcessor), patch(
                "src.pipeline.SlideAligner", FakeAligner
            ), patch("src.pipeline.build_source_documents", return_value=[]), patch(
                "src.pipeline.LocalRAG", FakeRag
            ), patch("src.pipeline.LectureAgent", FakeAgent), patch(
                "src.pipeline.validate_evidence_quality"
            ), patch("src.pipeline.validate_final_notes"), patch(
                "src.pipeline.validate_slide_summaries"
            ), patch(
                "src.pipeline.export_markdown", write_markdown
            ), patch("src.pipeline.export_pdf", write_pdf):
                result = pipeline.run(recording, slides, lecture_title="Queues")

        self.assertEqual(result.indexed_chunks, 1)
        self.assertEqual(result.lecture_title, "Queues")
        self.assertEqual(result.lecture_summary_markdown_path.name, "lecture_summary.md")
        self.assertEqual(result.lecture_summary_pdf_path.name, "lecture_summary.pdf")

    def test_audio_validation_rejects_non_finite_decoder_output(self) -> None:
        import numpy as np

        with self.assertRaisesRegex(AudioProcessingError, "non-finite"):
            AudioProcessor._validate_decoded_audio(np.array([0.0, np.nan], dtype=np.float32))

        validated = AudioProcessor._validate_decoded_audio(np.array([0.25, -0.5], dtype=np.float64))
        self.assertEqual(validated.dtype, np.float32)
        self.assertTrue(validated.flags.c_contiguous)

    def test_apple_whisper_filter_is_narrowly_scoped(self) -> None:
        with warnings.catch_warnings():
            with patch("src.audio_processor.platform.system", return_value="Darwin"), patch(
                "src.audio_processor.platform.machine", return_value="arm64"
            ):
                AudioProcessor._configure_whisper_warning_filter()
            matching_filters = [
                item
                for item in warnings.filters
                if item[0] == "ignore"
                and item[2] is RuntimeWarning
                and item[1] is not None
                and item[1].match("overflow encountered in matmul")
                and item[3] is not None
                and item[3].match("faster_whisper.feature_extractor")
            ]
            self.assertEqual(len(matching_filters), 1)

    def test_overlapping_transcription_chunks_do_not_duplicate_boundary_speech(self) -> None:
        class FakeAudio:
            def __len__(self) -> int:
                return 3_600 * 16_000

            def __getitem__(self, _key: object) -> "FakeAudio":
                return self

        class FakeModel:
            calls = 0

            def __init__(self, *_args: object, **_kwargs: object) -> None:
                pass

            def transcribe(self, *_args: object, **_kwargs: object) -> tuple[list[object], object]:
                FakeModel.calls += 1
                if FakeModel.calls == 1:
                    segments = [SimpleNamespace(start=1_790.0, end=1_805.0, text="boundary sentence")]
                else:
                    segments = [
                        SimpleNamespace(start=0.0, end=10.0, text="duplicate overlap"),
                        SimpleNamespace(start=20.0, end=30.0, text="new core speech"),
                    ]
                info = SimpleNamespace(language="en", language_probability=0.99)
                return segments, info

        config = PipelineConfig(media_chunk_seconds=1_800, media_overlap_seconds=15)
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "lecture.wav"
            source.touch()
            output = Path(directory) / "transcript.json"
            with patch("faster_whisper.WhisperModel", FakeModel), patch(
                "faster_whisper.audio.decode_audio", return_value=FakeAudio()
            ):
                payload = AudioProcessor(config).transcribe(source, output)
            self.assertEqual([item["text"] for item in payload["segments"]], ["boundary sentence", "new core speech"])
            self.assertEqual(payload["metadata"]["chunk_count"], 2)
            self.assertEqual(len(list((Path(directory) / "transcript_chunks").glob("*.json"))), 2)
            partial = json.loads((Path(directory) / "transcript.partial.json").read_text(encoding="utf-8"))
            self.assertFalse(partial["metadata"]["is_partial"])
            self.assertEqual(partial["metadata"]["completed_chunks"], 2)
            self.assertEqual(
                [item["text"] for item in partial["segments"]],
                ["boundary sentence", "new core speech"],
            )

    def test_failed_transcription_keeps_a_readable_partial_transcript(self) -> None:
        class FakeAudio:
            def __len__(self) -> int:
                return 3_600 * 16_000

            def __getitem__(self, _key: object) -> "FakeAudio":
                return self

        class FakeModel:
            calls = 0

            def __init__(self, *_args: object, **_kwargs: object) -> None:
                pass

            def transcribe(self, *_args: object, **_kwargs: object) -> tuple[list[object], object]:
                FakeModel.calls += 1
                if FakeModel.calls == 2:
                    raise RuntimeError("simulated decoder failure")
                return [SimpleNamespace(start=4.0, end=9.0, text="stored before failure")], SimpleNamespace(
                    language="en", language_probability=0.99
                )

        config = PipelineConfig(
            media_chunk_seconds=1_800,
            media_overlap_seconds=15,
            whisper_parallel_workers=1,
            language="en",
        )
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "lecture.wav"
            source.touch()
            output = Path(directory) / "transcript.json"
            with patch("faster_whisper.WhisperModel", FakeModel), patch(
                "faster_whisper.audio.decode_audio", return_value=FakeAudio()
            ):
                with self.assertRaisesRegex(AudioProcessingError, "simulated decoder failure"):
                    AudioProcessor(config).transcribe(source, output)

            partial = json.loads((Path(directory) / "transcript.partial.json").read_text(encoding="utf-8"))
            self.assertTrue(partial["metadata"]["is_partial"])
            self.assertEqual(partial["metadata"]["completed_chunks"], 1)
            self.assertEqual(partial["metadata"]["total_chunks"], 2)
            self.assertEqual(partial["paragraphs"][0]["text"], "stored before failure")

    def test_transcription_safe_stop_is_not_wrapped_as_an_audio_failure(self) -> None:
        class StopForLater(TaskControlSignal):
            pass

        class FakeAudio:
            def __len__(self) -> int:
                return 60 * 16_000

            def __getitem__(self, _key: object) -> "FakeAudio":
                return self

        class FakeModel:
            def __init__(self, *_args: object, **_kwargs: object) -> None:
                pass

            def transcribe(self, *_args: object, **_kwargs: object) -> tuple[list[object], object]:
                return [SimpleNamespace(start=1.0, end=3.0, text="checkpointed speech")], SimpleNamespace(
                    language="en", language_probability=0.99
                )

        def stop_after_checkpoint(event: dict[str, object]) -> None:
            if event.get("event") == "completed":
                raise StopForLater("save this task for later")

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "lecture.wav"
            source.touch()
            with patch("faster_whisper.WhisperModel", FakeModel), patch(
                "faster_whisper.audio.decode_audio", return_value=FakeAudio()
            ):
                with self.assertRaisesRegex(StopForLater, "save this task for later"):
                    AudioProcessor(PipelineConfig(language="en")).transcribe(
                        source,
                        Path(directory) / "transcript.json",
                        progress=stop_after_checkpoint,
                    )
            partial = json.loads((Path(directory) / "transcript.partial.json").read_text(encoding="utf-8"))
            self.assertEqual(partial["paragraphs"][0]["text"], "checkpointed speech")

    def test_two_hour_recording_chunk_plan_has_overlap_without_core_gaps(self) -> None:
        plans = AudioProcessor._build_chunk_plan(7_200, 1_800, 15)
        self.assertEqual(len(plans), 4)
        self.assertEqual((plans[0].core_start, plans[0].core_end), (0.0, 1_800.0))
        self.assertEqual((plans[1].extract_start, plans[1].extract_end), (1_785.0, 3_615.0))
        self.assertEqual((plans[-1].core_start, plans[-1].core_end), (5_400.0, 7_200))
        self.assertTrue(all(left.core_end == right.core_start for left, right in zip(plans, plans[1:])))

    def test_transcription_reuses_a_completed_chunk_checkpoint(self) -> None:
        class FakeAudio:
            def __len__(self) -> int:
                return 3_600 * 16_000

            def __getitem__(self, _key: object) -> "FakeAudio":
                return self

        class FakeModel:
            calls = 0

            def __init__(self, *_args: object, **_kwargs: object) -> None:
                pass

            def transcribe(self, *_args: object, **_kwargs: object) -> tuple[list[object], object]:
                FakeModel.calls += 1
                return [SimpleNamespace(start=20.0, end=30.0, text="new core speech")], SimpleNamespace(
                    language="en", language_probability=0.99
                )

        config = PipelineConfig(media_chunk_seconds=1_800, media_overlap_seconds=15, language="en")
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "lecture.wav"
            source.touch()
            output = Path(directory) / "transcript.json"
            checkpoint_dir = Path(directory) / "transcript_chunks"
            checkpoint_dir.mkdir()
            (checkpoint_dir / "chunk_0001.json").write_text(
                '{"chunk": 1, "core_start": 0.0, "core_end": 1800.0, "extract_start": 0.0, '
                '"extract_end": 1815.0, "segment_count": 1, "segments": [{"id": 1, "start": 1.0, '
                '"end": 2.0, "start_time": "00:00:01", "end_time": "00:00:02", "text": "saved", "media_chunk": 1}]}',
                encoding="utf-8",
            )
            events: list[dict[str, object]] = []
            with patch("faster_whisper.WhisperModel", FakeModel), patch(
                "faster_whisper.audio.decode_audio", return_value=FakeAudio()
            ):
                payload = AudioProcessor(config).transcribe(source, output, progress=events.append)
            self.assertEqual(FakeModel.calls, 1)
            self.assertEqual(payload["metadata"]["resumed_chunks"], 1)
            self.assertEqual([item["text"] for item in payload["segments"]], ["saved", "new core speech"])
            self.assertEqual([event["event"] for event in events], ["started", "reused", "completed"])

    def test_current_ollama_batch_embedding_response(self) -> None:
        class CurrentClient:
            def embed(self, **_kwargs: object) -> dict[str, list[list[float]]]:
                return {"embeddings": [[1.0, 2.0], [3.0, 4.0]]}

        embedder = OllamaEmbedder.__new__(OllamaEmbedder)
        embedder.config = PipelineConfig()
        embedder._client = CurrentClient()
        self.assertEqual(embedder.embed_documents(["a", "b"]), [[1.0, 2.0], [3.0, 4.0]])

    def test_older_ollama_embedding_fallback(self) -> None:
        class OlderClient:
            def embed(self, **_kwargs: object) -> None:
                raise AttributeError("old client")

            def embeddings(self, **_kwargs: object) -> dict[str, list[float]]:
                return {"embedding": [0.25, 0.75]}

        embedder = OllamaEmbedder.__new__(OllamaEmbedder)
        embedder.config = PipelineConfig()
        embedder._client = OlderClient()
        self.assertEqual(embedder.embed_documents(["a", "b"]), [[0.25, 0.75], [0.25, 0.75]])

    def test_chunking_respects_size_and_overlap(self) -> None:
        chunks = chunk_text("word " * 500, size=300, overlap=50)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(0 < len(chunk) <= 300 for chunk in chunks))

    def test_nearby_segments_become_one_paragraph(self) -> None:
        segments = [
            {"id": 1, "start": 0.0, "end": 1.0, "start_time": "00:00:00", "end_time": "00:00:01", "text": "Hello"},
            {"id": 2, "start": 1.2, "end": 2.0, "start_time": "00:00:01", "end_time": "00:00:02", "text": "world."},
        ]
        paragraphs = AudioProcessor._make_paragraphs(segments)
        self.assertEqual(len(paragraphs), 1)
        self.assertEqual(paragraphs[0]["text"], "Hello world.")

    def test_spoken_slide_reference(self) -> None:
        aligner = SlideAligner(PipelineConfig(), embedder=object())  # type: ignore[arg-type]
        self.assertEqual(aligner._spoken_slide_reference("Turn to slide number 8.", {1, 8}), 8)
        self.assertIsNone(aligner._spoken_slide_reference("Turn to slide 9.", {1, 8}))

    def test_alignment_rejects_incomplete_embedding_batches(self) -> None:
        class IncompleteEmbedder:
            def embed_documents(self, _texts: object) -> list[list[float]]:
                return []

        aligner = SlideAligner(PipelineConfig(), embedder=IncompleteEmbedder())  # type: ignore[arg-type]
        slides = [{"slide": 1, "title": "Queues", "content": "FIFO", "visual_text": []}]
        transcript = {"paragraphs": [{"id": 1, "start": 0.0, "end": 1.0, "text": "First in."}]}

        with tempfile.TemporaryDirectory() as directory, self.assertRaisesRegex(
            AlignmentError,
            "incomplete batch",
        ):
            aligner.align(slides, transcript, Path(directory) / "alignment.json")

    def test_alignment_metadata_is_added_to_transcript_chunks(self) -> None:
        slides = [{"slide": 1, "title": "Queues", "content": "Ready queue", "notes": "", "visual_text": []}]
        transcript = {
            "paragraphs": [{"id": 4, "start": 10.0, "end": 12.0, "text": "The scheduler selects a process."}]
        }
        alignment = {
            "paragraph_alignment": [
                {"paragraph_id": 4, "slide": 1, "method": "semantic", "confidence": 0.82}
            ]
        }
        documents = build_source_documents(slides, transcript, PipelineConfig(), alignment)
        transcript_document = next(item for item in documents if item.metadata["source"] == "transcript")
        self.assertEqual(transcript_document.metadata["aligned_slide"], 1)
        self.assertEqual(transcript_document.metadata["alignment_method"], "semantic")

    def test_timestamp_format(self) -> None:
        self.assertEqual(seconds_to_timestamp(3750), "01:02:30")

    def test_safe_filename_preserves_unicode_names(self) -> None:
        self.assertEqual(safe_filename("算法 lecture 1.pdf"), "算法_lecture_1.pdf")

    def test_hierarchical_batches_never_split_slide_blocks(self) -> None:
        blocks = ["a" * 60, "b" * 60, "c" * 60]
        self.assertEqual(LectureAgent._pack_blocks(blocks, 125), [blocks[0] + "\n\n" + blocks[1], blocks[2]])

    def test_lecture_agent_holds_qwen_guard_for_each_chat_call(self) -> None:
        class FakeClient:
            def chat(self, **kwargs: object) -> dict[str, dict[str, str]]:
                events.append("chat")
                calls.append(kwargs)
                return {"message": {"content": "Grounded notes"}}

        @contextmanager
        def guard():
            events.append("enter")
            try:
                yield
            finally:
                events.append("exit")

        events: list[str] = []
        calls: list[dict[str, object]] = []
        agent = LectureAgent.__new__(LectureAgent)
        agent.config = PipelineConfig()
        agent._client = FakeClient()
        agent._chat_guard = guard
        self.assertEqual(agent._chat("Write notes"), "Grounded notes")
        self.assertEqual(events, ["enter", "chat", "exit"])
        self.assertFalse(calls[0]["think"])
        self.assertEqual(calls[0]["options"]["num_predict"], 1_200)  # type: ignore[index]

    def test_fast_slide_notes_skip_the_deep_second_review_call(self) -> None:
        note = """## Concise summary
Grounded content.

## Important concepts
- Grounded concept.

## Exam points
- No exam-specific emphasis stated in the material."""

        class FakeRag:
            def search(self, *_args: object, **_kwargs: object) -> list[dict[str, object]]:
                return []

        slide = {"slide": 1, "title": "Topic", "content": "Evidence", "notes": "", "visual_text": []}
        aligned = {
            "slide": 1,
            "paragraphs": [
                {
                    "start_time": "00:00:01",
                    "end_time": "00:00:03",
                    "text": "The teacher adds a clarification.",
                    "alignment": {"method": "semantic", "confidence": 0.87},
                }
            ],
        }
        fast_calls: list[str] = []
        fast = LectureAgent.__new__(LectureAgent)
        fast.config = PipelineConfig(note_generation_profile="fast")
        fast.rag = FakeRag()
        fast._chat = lambda prompt: fast_calls.append(prompt) or note  # type: ignore[method-assign]
        self.assertEqual(
            fast._generate_slide(slide, aligned, "Slide"),
            "## Concise summary\nGrounded content.",
        )
        self.assertEqual(len(fast_calls), 1)
        self.assertIn("Include the essential meaning of the slide", fast_calls[0])
        self.assertIn("weave in every directly relevant teacher clarification", fast_calls[0])
        self.assertIn("alignment=semantic, confidence=0.87", fast_calls[0])

        deep_calls: list[str] = []
        deep = LectureAgent.__new__(LectureAgent)
        deep.config = PipelineConfig(note_generation_profile="deep")
        deep.rag = FakeRag()
        deep._chat = lambda prompt: deep_calls.append(prompt) or note  # type: ignore[method-assign]
        self.assertEqual(deep._generate_slide(slide, aligned, "Slide"), note)
        self.assertEqual(len(deep_calls), 2)

    def test_deep_note_bounds_the_combined_summary_without_losing_review_sections(self) -> None:
        note = "\n".join(
            [
                "## Concise summary",
                " ".join(f"word{index}" for index in range(100)),
                "",
                "## Important concepts",
                "- Grounded concept.",
                "",
                "## Exam points",
                "- Grounded exam point.",
            ]
        )
        bounded = LectureAgent._bound_concise_summary(note)

        self.assertEqual(len(LectureAgent.concise_summary(bounded).split()), 90)
        self.assertIn("## Important concepts\n- Grounded concept.", bounded)
        self.assertIn("## Exam points\n- Grounded exam point.", bounded)

    def test_concise_note_retains_content_with_alternate_model_headings(self) -> None:
        for response in (
            "### Concise Summary\nA policy maps states to actions.",
            "## Concise summary:\nA policy maps states to actions.",
            "## Policy\nA policy maps states to actions.",
            "```markdown\n## Concise summary\nA policy maps states to actions.\n```",
        ):
            with self.subTest(response=response):
                self.assertEqual(LectureAgent.concise_summary(response), "A policy maps states to actions.")

    def test_placeholder_checkpoint_is_regenerated_while_valid_notes_are_reused(self) -> None:
        agent = LectureAgent.__new__(LectureAgent)
        agent.config = PipelineConfig()
        slides = [
            {"slide": 1, "title": "Policy", "content": "Maps states to actions."},
            {"slide": 2, "title": "Reward", "content": "Immediate feedback."},
        ]
        alignment = {"slides": [{"slide": 1, "paragraphs": []}, {"slide": 2, "paragraphs": []}]}
        generated = []
        def generate(slide, *_args):
            generated.append(slide["slide"])
            return "## Concise summary\nA policy maps states to actions."
        agent._generate_slide = generate
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for slide, content in zip(slides, (
                "## Concise summary\nNo concise source-grounded summary is available for this slide.",
                "## Concise summary\nRewards provide immediate feedback.",
            )):
                signature = agent._slide_checkpoint_signature(slide, {"paragraphs": []}, "Slide")
                agent._save_checkpoint(root / f"slide_{slide['slide']:04d}.json", "slide", signature, content)
            notes = agent.generate_lecture_notes(slides, alignment, checkpoint_dir=root)
        self.assertEqual(generated, [1])
        self.assertIn("A policy maps states to actions.", notes)
        self.assertIn("Rewards provide immediate feedback.", notes)
        self.assertNotIn("No concise", notes)

    def test_fast_note_retries_a_placeholder_before_checkpointing(self) -> None:
        agent = LectureAgent.__new__(LectureAgent)
        agent.config = PipelineConfig()
        agent.rag = SimpleNamespace(search=lambda *args, **kwargs: [])
        responses = iter([
            "## Concise summary\nNo concise source-grounded summary is available for this slide.",
            "## Concise summary\nA policy maps states to actions.",
        ])
        agent._chat = lambda prompt: next(responses)
        result = agent._generate_slide({"slide": 1, "title": "Policy", "content": "Maps states to actions."}, {"paragraphs": []}, "Slide")
        self.assertIn("A policy maps states to actions.", result)

    def test_lecture_agent_does_not_wrap_a_safe_stop_as_an_ollama_failure(self) -> None:
        class StopForLater(TaskControlSignal):
            pass

        @contextmanager
        def guard():
            raise StopForLater("pause summary")
            yield

        agent = LectureAgent.__new__(LectureAgent)
        agent.config = PipelineConfig()
        agent._client = object()
        agent._chat_guard = guard
        with self.assertRaisesRegex(StopForLater, "pause summary"):
            agent._chat("Write notes")

    def test_lecture_summary_covers_all_saved_slide_summaries_and_reuses_its_checkpoint(self) -> None:
        agent = LectureAgent.__new__(LectureAgent)
        agent.config = PipelineConfig()
        agent._chat_guard = None
        calls: list[str] = []
        agent._chat = lambda prompt: calls.append(prompt) or "A grounded lecture overview."  # type: ignore[method-assign]
        summaries = [
            {"slide": 2, "title": "Second", "summary": "Second concept."},
            {"slide": 1, "title": "First", "summary": "First concept."},
        ]

        with tempfile.TemporaryDirectory() as directory:
            checkpoints = Path(directory) / "notes_checkpoints"
            first = agent.generate_lecture_summary(
                "Overview",
                summaries,
                checkpoint_dir=checkpoints,
            )
            second = agent.generate_lecture_summary(
                "Overview",
                summaries,
                checkpoint_dir=checkpoints,
            )

        self.assertEqual(first, "# Overview — General Summary\n\nA grounded lecture overview.\n")
        self.assertEqual(second, first)
        self.assertEqual(len(calls), 1)
        self.assertIn("Slide 1: First", calls[0])
        self.assertIn("Slide 2: Second", calls[0])

    def test_source_grounded_summary_is_a_general_overview_not_a_slide_walkthrough(self) -> None:
        summary = LectureAgent.source_grounded_summary(
            "Overview",
            [
                {"slide": 2, "title": "Second", "summary": "Second concept."},
                {"slide": 1, "title": "First", "summary": "First concept."},
            ],
        )

        self.assertIn("First concept.", summary)
        self.assertIn("Second concept.", summary)
        self.assertNotIn("###", summary)
        self.assertNotIn("Slide 1", summary)

    def test_lecture_notes_resume_after_the_last_completed_slide_checkpoint(self) -> None:
        class StopForLater(TaskControlSignal):
            pass

        slides = [
            {"slide": 1, "title": "First", "content": "Alpha", "notes": "", "visual_text": []},
            {"slide": 2, "title": "Second", "content": "Beta", "notes": "", "visual_text": []},
        ]
        alignment = {
            "slides": [
                {"slide": 1, "paragraphs": []},
                {"slide": 2, "paragraphs": []},
            ]
        }
        slide_note = """## Concise summary
Grounded content.

## Important concepts
- Grounded concept.

## Exam points
- No exam-specific emphasis stated in the material."""
        final_sections = """# Complete Lecture Summary
Summary.

# Key Definitions
- No explicit definitions were provided.

# Important Formulas
- No formulas were provided in the lecture material.

# Possible Exam Questions
- Review the key concepts."""

        def make_agent(generated: list[int]) -> LectureAgent:
            agent = LectureAgent.__new__(LectureAgent)
            agent.config = PipelineConfig()
            agent.rag = object()
            agent._chat_guard = None

            def generate_slide(slide: dict[str, object], *_args: object) -> str:
                generated.append(int(slide["slide"]))
                return slide_note

            agent._generate_slide = generate_slide  # type: ignore[method-assign]
            agent._hierarchical_digest = lambda _sections: "Digest"  # type: ignore[method-assign]
            agent._generate_overview = lambda _title, _digest: "Overview"  # type: ignore[method-assign]
            agent._generate_final_sections = lambda _title, _digest: final_sections  # type: ignore[method-assign]
            return agent

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            checkpoints = root / "notes_checkpoints"
            partial = root / "lecture_notes.partial.md"
            first_generated: list[int] = []

            def stop_before_second(index: int, _total: int, _message: str) -> None:
                if index == 2:
                    raise StopForLater("stop after slide one")

            with self.assertRaisesRegex(StopForLater, "stop after slide one"):
                make_agent(first_generated).generate_lecture_notes(
                    slides,
                    alignment,
                    progress=stop_before_second,
                    checkpoint_dir=checkpoints,
                    partial_output_path=partial,
                )

            self.assertEqual(first_generated, [1])
            self.assertTrue((checkpoints / "slide_0001.json").is_file())
            self.assertFalse((checkpoints / "slide_0002.json").exists())
            self.assertIn("1 of 2 slides completed", partial.read_text(encoding="utf-8"))

            resumed_generated: list[int] = []
            messages: list[str] = []
            notes = make_agent(resumed_generated).generate_lecture_notes(
                slides,
                alignment,
                progress=lambda _index, _total, message: messages.append(message),
                checkpoint_dir=checkpoints,
                partial_output_path=partial,
            )

            self.assertEqual(resumed_generated, [2])
            self.assertTrue(any("Reusing 1 completed slide note checkpoints" in item for item in messages))
            self.assertTrue(any("slide 2 of 2" in item for item in messages))
            self.assertEqual(notes.count("# Slide 1: First"), 1)
            self.assertEqual(notes.count("# Slide 2: Second"), 1)
            self.assertIn("2 of 2 slides completed", partial.read_text(encoding="utf-8"))
            self.assertNotIn("## Slide content", notes)
            self.assertNotIn("# Complete Lecture Summary", notes)
            self.assertEqual(notes.count("Grounded content."), 2)

    def test_quality_gate_rejects_mostly_temporal_alignment(self) -> None:
        slides = [{"slide": 1, "content": "Topic", "notes": "", "visual_text": []}]
        transcript = {"paragraphs": [{"id": index} for index in range(10)]}
        alignment = {
            "paragraph_alignment": [
                {"paragraph_id": index, "slide": 1, "method": "temporal_fallback" if index < 8 else "semantic"}
                for index in range(10)
            ],
            "slides": [{"slide": 1, "paragraph_ids": list(range(10))}],
        }
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(QualityGateError):
                validate_evidence_quality(slides, transcript, alignment, Path(directory) / "quality.json")

    def test_slide_only_evidence_is_valid_without_a_transcript(self) -> None:
        slides = [{"slide": 1, "content": "Artificial intelligence", "notes": "", "visual_text": []}]
        transcript = {"paragraphs": []}
        alignment = {"paragraph_alignment": [], "slides": [{"slide": 1, "paragraph_ids": []}]}
        with tempfile.TemporaryDirectory() as directory:
            report = validate_evidence_quality(slides, transcript, alignment, Path(directory) / "quality.json")
        self.assertNotEqual(report["status"], "failed")

    def test_recording_only_sections_preserve_timestamped_paragraphs(self) -> None:
        transcript = {
            "paragraphs": [
                {"id": 1, "start": 10.0, "end": 20.0, "start_time": "00:00:10", "end_time": "00:00:20", "text": "First topic."},
                {"id": 2, "start": 320.0, "end": 340.0, "start_time": "00:05:20", "end_time": "00:05:40", "text": "Second topic."},
            ]
        }
        sections = LecturePipeline._recording_sections(transcript, section_seconds=300)
        self.assertEqual([section["section_kind"] for section in sections], ["recording", "recording"])
        with tempfile.TemporaryDirectory() as directory:
            alignment = LecturePipeline._recording_alignment(sections, transcript, Path(directory) / "alignment.json")
        self.assertEqual([item["slide"] for item in alignment["paragraph_alignment"]], [1, 2])
        self.assertTrue(all(item["method"] == "recording_section" for item in alignment["paragraph_alignment"]))

    def test_final_note_gate_requires_every_slide(self) -> None:
        incomplete = """# Lecture
## Overall Summary
# Slide 1: A
# Complete Lecture Summary
# Key Definitions
# Important Formulas
# Possible Exam Questions
"""
        with self.assertRaises(QualityGateError):
            validate_final_notes(incomplete, slide_count=2)

    def test_slide_summary_gate_requires_source_coverage_and_one_note_per_slide(self) -> None:
        slides = [
            {"slide": 1, "title": "Queues", "content": "FIFO", "notes": "", "visual_text": []},
            {"slide": 2, "title": "Stacks", "content": "LIFO", "notes": "", "visual_text": []},
        ]
        alignment = {
            "slides": [
                {
                    "slide": 1,
                    "paragraphs": [{"text": "The teacher contrasts queues with stacks."}],
                },
                {"slide": 2, "paragraphs": []},
            ]
        }
        valid = [
            {
                "slide": 1,
                "summary": "Queues process earlier arrivals first, unlike stacks.",
                "sources": {"slide": True, "teacher_audio": True},
            },
            {
                "slide": 2,
                "summary": "Stacks remove the most recently added item first.",
                "sources": {"slide": True, "teacher_audio": False},
            },
        ]
        validate_slide_summaries(slides, alignment, valid)

        invalid = [dict(valid[0]), {**valid[1], "sources": {"slide": True, "teacher_audio": True}}]
        with self.assertRaisesRegex(QualityGateError, "source-coverage metadata"):
            validate_slide_summaries(slides, alignment, invalid)

    def test_cloud_endpoints_and_models_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            PipelineConfig(ollama_host="https://ollama.com").validate()
        with self.assertRaises(ValueError):
            PipelineConfig(llm_model="gpt-oss:120b-cloud").validate()


if __name__ == "__main__":
    unittest.main()

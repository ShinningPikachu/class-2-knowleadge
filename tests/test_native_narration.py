"""Exercise the native narration state machine using the installed Swift compiler."""

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


@unittest.skipUnless(sys.platform == "darwin" and shutil.which("swiftc"), "requires macOS and Swift")
class NativeNarrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.directory = tempfile.TemporaryDirectory(prefix="narration-tests-")
        cls.addClassCleanup(cls.directory.cleanup)
        root = Path(__file__).resolve().parents[1]
        temporary = Path(cls.directory.name)
        cls.executable = temporary / "narration-tests"
        sdk = Path("/Library/Developer/CommandLineTools/SDKs/MacOSX26.5.sdk")
        if not sdk.is_dir():
            sdk = Path(subprocess.check_output(["xcrun", "--show-sdk-path"], text=True).strip())
        result = subprocess.run([
            "swiftc", "-sdk", str(sdk), "-module-cache-path", str(temporary / "modules"),
            "-parse-as-library",
            str(root / "macos/Sources/ClassKnowledgeApp/NarrationSequence.swift"),
            str(root / "macos/Tests/ClassKnowledgeAppTests/NarrationSequenceTests.swift"),
            "-o", str(cls.executable),
        ], capture_output=True, text=True, timeout=90)
        if result.returncode:
            raise RuntimeError(result.stderr)

    def run_scenario(self, scenario: str) -> None:
        result = subprocess.run([str(self.executable), scenario], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_natural_completion_continues_exactly_once(self) -> None:
        self.run_scenario("completion")

    def test_manual_navigation_discards_late_audio(self) -> None:
        self.run_scenario("navigation")

    def test_stopping_playback_prevents_continuation(self) -> None:
        self.run_scenario("stop")

    def test_older_generations_cannot_replace_current_playback(self) -> None:
        self.run_scenario("generation")

    def test_final_slide_does_not_loop(self) -> None:
        self.run_scenario("last-slide")

    def test_language_and_document_changes_cancel_continuation(self) -> None:
        self.run_scenario("language")

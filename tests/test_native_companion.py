"""Compile and exercise native reader tabs with delayed backend responses."""

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


@unittest.skipUnless(sys.platform == "darwin" and shutil.which("swiftc"), "requires macOS and Swift")
class NativeCompanionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(prefix="companion-swift-tests-")
        cls.addClassCleanup(cls.directory.cleanup)
        root = Path(__file__).resolve().parents[1]
        temporary = Path(cls.directory.name)
        cls.executable = temporary / "companion-tests"
        sdk = Path("/Library/Developer/CommandLineTools/SDKs/MacOSX26.5.sdk")
        if not sdk.is_dir():
            sdk = Path(subprocess.check_output(["xcrun", "--show-sdk-path"], text=True).strip())
        sources = root / "macos/Sources/ClassKnowledgeApp"
        result = subprocess.run([
            "swiftc", "-sdk", str(sdk), "-module-cache-path", str(temporary / "modules"), "-parse-as-library",
            str(sources / "Models.swift"), str(sources / "ThesisCompanionModel.swift"),
            str(root / "macos/Tests/ClassKnowledgeAppTests/ThesisCompanionTests.swift"),
            "-o", str(cls.executable),
        ], capture_output=True, text=True, timeout=90)
        if result.returncode:
            raise RuntimeError(result.stderr)

    def run_scenario(self, scenario):
        result = subprocess.run([str(self.executable), scenario], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_tab_positions_conversations_and_closing(self):
        self.run_scenario("tabs")

    def test_additional_drops_during_import_are_not_lost(self):
        self.run_scenario("drops")

    def test_late_answers_stay_with_their_tab(self):
        self.run_scenario("answers")

    def test_recent_files_reopen_without_original_paths(self):
        self.run_scenario("history")

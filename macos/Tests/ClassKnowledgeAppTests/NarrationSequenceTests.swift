import Foundation

private func expect(_ condition: @autoclosure () -> Bool, file: StaticString = #file, line: UInt = #line) {
    precondition(condition(), "Expected true", file: file, line: line)
}

private func expectFalse(_ condition: @autoclosure () -> Bool, file: StaticString = #file, line: UInt = #line) {
    precondition(!condition(), "Expected false", file: file, line: line)
}

// A standalone harness keeps these tests runnable with Command Line Tools,
// including installations without the XCTest framework supplied by full Xcode.
@main
struct NarrationSequenceTests {
    static func main() {
        switch CommandLine.arguments.dropFirst().first {
        case "completion": testNaturalCompletionContinuesExactlyOnceOnTheExpectedSlide()
        case "navigation": testManualNavigationDuringGenerationDiscardsLateAudio()
        case "stop": testStopOrManualNavigationDuringPlaybackDoesNotContinue()
        case "generation": testNewPlaybackRejectsAnEarlierGeneration()
        case "last-slide": testFinalSlideStopsAndCannotRestartFromAContentChange()
        case "language": testLanguageChangesOrLeavingTheReaderCancelPendingContinuation()
        default: fatalError("Unknown test scenario")
        }
    }

    static func testNaturalCompletionContinuesExactlyOnceOnTheExpectedSlide() {
        var sequence = NarrationSequence()
        let request = sequence.start()
        expect(sequence.generated(request))
        expect(sequence.finished(nextContentID: "deck:2:English"))
        expectFalse(sequence.finished(nextContentID: "deck:3:English"))
        expect(sequence.contentChanged(to: "deck:2:English"))
        expectFalse(sequence.contentChanged(to: "deck:2:English"))
        let secondRequest = sequence.start()
        expect(sequence.generated(secondRequest))
        expect(sequence.finished(nextContentID: "deck:3:English"))
        expect(sequence.contentChanged(to: "deck:3:English"))
    }

    static func testManualNavigationDuringGenerationDiscardsLateAudio() {
        var sequence = NarrationSequence()
        let request = sequence.start()
        expectFalse(sequence.contentChanged(to: "deck:2:English"))
        expectFalse(sequence.generated(request))
        expectFalse(sequence.contains(request))
        expectFalse(sequence.finished(nextContentID: "deck:3:English"))
    }

    static func testStopOrManualNavigationDuringPlaybackDoesNotContinue() {
        for manualNavigation in [true, false] {
            var sequence = NarrationSequence()
            let request = sequence.start()
            expect(sequence.generated(request))
            if manualNavigation {
                expectFalse(sequence.contentChanged(to: "deck:4:English"))
            } else {
                sequence.stop()
            }
            expectFalse(sequence.finished(nextContentID: "deck:2:English"))
        }
    }

    static func testNewPlaybackRejectsAnEarlierGeneration() {
        var sequence = NarrationSequence()
        let earlier = sequence.start()
        let current = sequence.start()
        expectFalse(sequence.generated(earlier))
        expect(sequence.contains(current))
        expect(sequence.generated(current))
        expectFalse(sequence.generated(earlier))
        expect(sequence.contains(current))
    }

    static func testFinalSlideStopsAndCannotRestartFromAContentChange() {
        var sequence = NarrationSequence()
        let request = sequence.start()
        expect(sequence.generated(request))
        expectFalse(sequence.finished(nextContentID: nil))
        expectFalse(sequence.contains(request))
        expectFalse(sequence.contentChanged(to: "deck:1:English"))
    }

    static func testLanguageChangesOrLeavingTheReaderCancelPendingContinuation() {
        for content in ["deck:2:Mandarin", "other-deck:2:English"] {
            var sequence = NarrationSequence()
            let request = sequence.start()
            expect(sequence.generated(request))
            expect(sequence.finished(nextContentID: "deck:2:English"))
            expectFalse(sequence.contentChanged(to: content))
            expectFalse(sequence.contentChanged(to: "deck:2:English"))
        }
    }
}

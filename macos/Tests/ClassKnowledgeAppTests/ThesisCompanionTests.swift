import Foundation

/// Delayed service replies exercise real tab switching and import interleaving.
@MainActor
final class BackendClient {
    var opened: [String] = []
    var recentFiles: [CompanionRecentFile] = []
    func call<T: Decodable>(_ method: String, params: [String: Any] = [:], as type: T.Type = T.self) async throws -> T {
        try await Task.sleep(for: .milliseconds(50))
        if method == "companion.history" { return recentFiles as! T }
        if method == "companion.forget" {
            if let id = params["id"] as? String { recentFiles.removeAll { $0.id == id } }
            else { recentFiles = [] }
            return recentFiles as! T
        }
        if method == "companion.reopen" {
            let id = params["id"] as! String
            opened.append("history:\(id)")
            return makeDocument(id) as! T
        }
        if method == "companion.open" {
            let path = params["path"] as? String ?? ""
            if path.hasSuffix("broken.pdf") { throw CocoaError(.fileReadCorruptFile) }
            opened.append(path)
            return makeDocument(URL(fileURLWithPath: path).lastPathComponent) as! T
        }
        return AgentReply(answer: "Reply for \(params["name"] ?? "")", sources: [], pendingAction: nil) as! T
    }
}

func makeDocument(_ id: String) -> CompanionDocument {
    CompanionDocument(id: id, name: id, pdfPath: "/tmp/\(id)", pages: (1...3).map { CompanionPage(number: $0, text: "\(id) page \($0)") }, notice: "")
}

@main
struct ThesisCompanionTests {
    @MainActor
    static func main() async {
        switch CommandLine.arguments.last {
        case "tabs": testTabStateAndClosing()
        case "drops": await testFilesArrivingDuringPreparation()
        case "answers": await testResponsesStayWithTheirTab()
        case "history": await testRecentFilesReopenWithoutOriginalPaths()
        default: fatalError("Unknown scenario")
        }
    }

    @MainActor
    static func testTabStateAndClosing() {
        let reader = ThesisCompanionModel()
        reader.add(makeDocument("A.pdf"))
        reader.page = 2
        reader.zoom = 1.75
        reader.selection = "passage A"
        reader.draft = "question A"
        reader.messages = [AgentMessage(role: "user", content: "conversation A")]
        reader.add(makeDocument("B.pdf"))
        expect(reader.page == 1 && reader.zoom == 1 && reader.messages.isEmpty, "new tab starts clean")
        reader.page = 3
        reader.zoom = 2.5
        reader.activate("A.pdf")
        expect(reader.page == 2 && reader.zoom == 1.75, "page and zoom restored")
        expect(reader.selection == "passage A" && reader.draft == "question A", "selection and draft restored")
        expect(reader.messages.first?.content == "conversation A", "conversation restored")
        reader.add(makeDocument("A.pdf"))
        expect(reader.documents.count == 2 && reader.page == 2, "duplicate opens existing tab")
        reader.close("A.pdf")
        expect(reader.document?.id == "B.pdf" && reader.page == 3 && reader.zoom == 2.5, "closing selects adjacent tab with its position")
        reader.close("B.pdf")
        expect(reader.document == nil && reader.documents.isEmpty && reader.draft.isEmpty, "closing last tab returns empty screen")
        reader.add(makeDocument("A.pdf"))
        expect(reader.page == 1 && reader.selection.isEmpty && reader.messages.isEmpty, "closed tab data does not leak into reopened tab")
    }

    @MainActor
    static func testFilesArrivingDuringPreparation() async {
        let reader = ThesisCompanionModel()
        let backend = BackendClient()
        let first = Task { await reader.open(backend: backend, paths: [URL(fileURLWithPath: "/A.pdf")]) }
        while !reader.isOpening { await Task.yield() }
        await reader.open(backend: backend, paths: [URL(fileURLWithPath: "/broken.pdf"), URL(fileURLWithPath: "/B.pdf"), URL(fileURLWithPath: "/C.pdf")])
        await first.value
        expect(reader.documents.map(\.id) == ["A.pdf", "B.pdf", "C.pdf"], "incoming files queued; failed file does not discard others")
        expect(reader.document?.id == "C.pdf" && !reader.isOpening && reader.error != nil, "last successful file shown and failure reported")
    }

    @MainActor
    static func testResponsesStayWithTheirTab() async {
        let reader = ThesisCompanionModel()
        let backend = BackendClient()
        reader.add(makeDocument("A.pdf"))
        let first = Task { await reader.ask("Explain A", backend: backend, config: NativeSettings()) }
        while !reader.isAnswering { await Task.yield() }
        reader.add(makeDocument("B.pdf"))
        await first.value
        expect(reader.messages.isEmpty, "background answer does not appear on another file")
        reader.activate("A.pdf")
        expect(reader.messages.last?.content == "Reply for A.pdf" && !reader.isAnswering, "answer retained in its original tab")
        let second = Task { await reader.ask("Explain again", backend: backend, config: NativeSettings()) }
        while !reader.isAnswering { await Task.yield() }
        reader.close("A.pdf")
        reader.add(makeDocument("A.pdf"))
        await second.value
        expect(reader.messages.isEmpty && !reader.isAnswering, "late reply to closed tab discarded even if file reopened")
    }

    @MainActor
    static func testRecentFilesReopenWithoutOriginalPaths() async {
        let backend = BackendClient()
        backend.recentFiles = [CompanionRecentFile(id: "A.pdf", name: "A.pdf", location: "Lecture 01", openedAt: 1, pageCount: 3, available: true)]
        let reader = ThesisCompanionModel()
        await reader.refreshHistory(backend: backend)
        expect(reader.recentFiles.count == 1, "past files load before opening any tabs")
        await reader.open(backend: backend, historyID: "A.pdf")
        expect(reader.document?.id == "A.pdf" && backend.opened == ["history:A.pdf"], "history opens saved document by identifier")
        reader.close("A.pdf")
        expect(reader.recentFiles.count == 1, "closing a tab keeps its history")
        await reader.open(backend: backend, historyID: "A.pdf")
        await reader.forgetHistory(backend: backend)
        expect(reader.recentFiles.isEmpty && reader.document?.id == "A.pdf", "clearing history keeps the open document")
        reader.clear()
        expect(reader.recentFiles.isEmpty && reader.historyError == nil, "workspace changes clear the displayed history")
    }

    static func expect(_ condition: Bool, _ message: String) {
        if !condition { fatalError(message) }
    }
}

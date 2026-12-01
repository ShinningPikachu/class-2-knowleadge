import Combine
import Foundation

struct CompanionPage: Decodable, Identifiable {
    let number: Int
    let text: String
    var id: Int { number }
}

struct CompanionDocument: Decodable, Identifiable {
    let id: String
    let name: String
    let pdfPath: String
    let pages: [CompanionPage]
    let notice: String
}

struct CompanionRecentFile: Decodable, Identifiable {
    let id: String
    let name: String
    let location: String
    let openedAt: Double
    let pageCount: Int
    let available: Bool
}

@MainActor
final class ThesisCompanionModel: ObservableObject {
    @Published var documents: [CompanionDocument] = []
    @Published private(set) var document: CompanionDocument?
    @Published var page = 1
    @Published var selection = ""
    @Published var zoom: CGFloat = 1
    @Published var draft = ""
    @Published var messages: [AgentMessage] = []
    @Published var isOpening = false
    @Published var isAnswering = false
    @Published var error: String?
    @Published var configuration: NativeSettings?
    @Published var recentFiles: [CompanionRecentFile] = []
    @Published var isLoadingHistory = false
    @Published var historyError: String?
    private var historyRequest = UUID()
    private var conversations: [String: [AgentMessage]] = [:]
    private struct ReadingPosition {
        var page: Int
        var zoom: CGFloat
        var selection: String
        var draft: String
    }
    private var positions: [String: ReadingPosition] = [:]
    private var openingRequests: [[String: Any]] = []
    private var sessionGeneration = UUID()
    private var pendingQuestions: [String: UUID] = [:]

    var pageText: String {
        guard let document, document.pages.indices.contains(page - 1) else { return "" }
        return document.pages[page - 1].text
    }

    func activate(_ id: String) {
        guard let next = documents.first(where: { $0.id == id }), next.id != document?.id else { return }
        if let document {
            conversations[document.id] = messages
            positions[document.id] = ReadingPosition(page: page, zoom: zoom, selection: selection, draft: draft)
        }
        isAnswering = pendingQuestions[id] != nil
        document = next
        page = positions[id]?.page ?? 1
        zoom = positions[id]?.zoom ?? 1
        selection = positions[id]?.selection ?? ""
        draft = positions[id]?.draft ?? ""
        messages = conversations[id] ?? []
        error = nil
    }

    func close(_ id: String) {
        guard let index = documents.firstIndex(where: { $0.id == id }) else { return }
        documents.remove(at: index)
        pendingQuestions.removeValue(forKey: id)
        if document?.id == id {
            if !documents.isEmpty {
                activate(documents[min(index, documents.count - 1)].id)
            } else {
                document = nil
                page = 1
                zoom = 1
                selection = ""
                draft = ""
                messages = []
                isAnswering = false
                error = nil
            }
        }
        conversations.removeValue(forKey: id)
        positions.removeValue(forKey: id)
    }

    func add(_ prepared: CompanionDocument) {
        if !documents.contains(where: { $0.id == prepared.id }) { documents.append(prepared) }
        activate(prepared.id)
    }

    func open(backend: BackendClient, paths: [URL] = [], documentID: String? = nil, historyID: String? = nil) async {
        // File promises can arrive one at a time while an earlier file is still
        // preparing. Queue every drop instead of silently ignoring later files.
        if let historyID {
            openingRequests.append(["history_id": historyID])
        } else {
            openingRequests.append(contentsOf: documentID.map { [["document_id": $0]] } ?? paths.map { ["path": $0.path] })
        }
        guard !isOpening else { return }
        isOpening = true
        error = nil
        let generation = sessionGeneration
        defer { if generation == sessionGeneration { isOpening = false } }
        var failures: [String] = []
        while !openingRequests.isEmpty {
            let params = openingRequests.removeFirst()
            do {
                let prepared: CompanionDocument
                if let historyID = params["history_id"] as? String {
                    prepared = try await backend.call("companion.reopen", params: ["id": historyID])
                } else {
                    prepared = try await backend.call("companion.open", params: params)
                }
                guard generation == sessionGeneration else { return }
                add(prepared)
            } catch {
                guard generation == sessionGeneration else { return }
                failures.append(error.localizedDescription)
            }
        }
        if !failures.isEmpty { error = failures.joined(separator: "\n") }
        await refreshHistory(backend: backend)
    }

    func refreshHistory(backend: BackendClient) async {
        let generation = sessionGeneration
        let request = UUID()
        historyRequest = request
        isLoadingHistory = true
        historyError = nil
        defer { if historyRequest == request { isLoadingHistory = false } }
        do {
            let files: [CompanionRecentFile] = try await backend.call("companion.history")
            guard generation == sessionGeneration, historyRequest == request else { return }
            recentFiles = files
        } catch {
            if generation == sessionGeneration, historyRequest == request { historyError = error.localizedDescription }
        }
    }

    func forgetHistory(_ id: String? = nil, backend: BackendClient) async {
        let generation = sessionGeneration
        let request = UUID()
        historyRequest = request
        isLoadingHistory = true
        defer { if historyRequest == request { isLoadingHistory = false } }
        do {
            let files: [CompanionRecentFile] = try await backend.call(
                "companion.forget", params: id.map { ["id": $0] } ?? [:]
            )
            guard generation == sessionGeneration, historyRequest == request else { return }
            recentFiles = files
            historyError = nil
        } catch {
            if generation == sessionGeneration, historyRequest == request { historyError = error.localizedDescription }
        }
    }

    func ask(_ question: String, backend: BackendClient, config: NativeSettings) async {
        guard let document, !isAnswering else { return }
        let cleaned = question.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !cleaned.isEmpty else { return }
        let passage = selection.trimmingCharacters(in: .whitespacesAndNewlines)
        let provider = config.agentProvider == "codex" ? "Codex" : config.agentProvider == "dsh" ? "DeepSeek Harness" : config.llmModel
        let displayed = passage.isEmpty ? cleaned : "“\(passage)”\n\n\(cleaned)"
        messages.append(AgentMessage(role: "user", content: "Page \(page) · \(provider)\n\n\(displayed)"))
        isAnswering = true
        error = nil
        let generation = sessionGeneration
        let questionID = UUID()
        pendingQuestions[document.id] = questionID
        do {
            let reply: AgentReply = try await backend.call("companion.ask", params: [
                "id": document.id, "name": document.name, "page": page,
                "selection": passage, "question": cleaned, "config": config.dictionary(),
            ])
            let answer = AgentMessage(role: "assistant", content: reply.answer, sources: reply.sources)
            guard generation == sessionGeneration, pendingQuestions[document.id] == questionID else { return }
            if self.document?.id == document.id {
                messages.append(answer)
            } else {
                conversations[document.id, default: []].append(answer)
            }
        } catch {
            if generation == sessionGeneration, pendingQuestions[document.id] == questionID,
               self.document?.id == document.id {
                self.error = error.localizedDescription
            }
        }
        if generation == sessionGeneration, pendingQuestions[document.id] == questionID {
            pendingQuestions.removeValue(forKey: document.id)
            isAnswering = pendingQuestions[self.document?.id ?? ""] != nil
        }
    }

    func clear() {
        sessionGeneration = UUID()
        historyRequest = UUID()
        recentFiles = []
        isLoadingHistory = false
        historyError = nil
        pendingQuestions = [:]
        documents = []
        document = nil
        messages = []
        conversations = [:]
        positions = [:]
        openingRequests = []
        page = 1
        zoom = 1
        draft = ""
        selection = ""
        isAnswering = false
        isOpening = false
        configuration = nil
        error = nil
    }
}

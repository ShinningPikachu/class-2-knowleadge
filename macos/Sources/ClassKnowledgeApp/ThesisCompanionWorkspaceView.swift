import AppKit
import PDFKit
import SwiftUI
import UniformTypeIdentifiers

struct ThesisCompanionWorkspaceView: View {
    @EnvironmentObject private var model: AppModel
    @ObservedObject var reader: ThesisCompanionModel
    @State private var choosingLecture = false
    @State private var showingHistory = false
    @State private var isDropTargeted = false
    @State private var showPageText = false

    private var config: Binding<NativeSettings> {
        Binding(get: { reader.configuration ?? model.settings }, set: { reader.configuration = $0 })
    }

    var body: some View {
        VStack(spacing: 0) {
            header
                .background { fileDropReceiver }
            documentTabs
            Divider()
            if let error = reader.error {
                HStack {
                    Label(error, systemImage: "exclamationmark.triangle")
                        .foregroundStyle(.red).textSelection(.enabled)
                    Spacer()
                    Button("Dismiss") { reader.error = nil }
                }
                .font(.callout).padding(12)
                Divider()
            }
            if let document = reader.document {
                HSplitView {
                    documentReader(document)
                        .frame(minWidth: 420, maxWidth: .infinity, maxHeight: .infinity)
                    explanationPanel
                        .frame(minWidth: 300, idealWidth: 380, maxWidth: 560, maxHeight: .infinity)
                }
            } else {
                welcome
            }
        }
        .overlay {
            if reader.isOpening {
                VStack(spacing: 12) {
                    ProgressView()
                    Text("Preparing your document…").font(.headline)
                    Text("PowerPoint conversion and scanned pages may take longer.")
                        .font(.caption).foregroundStyle(.secondary)
                }
                .padding(28).background(.regularMaterial, in: RoundedRectangle(cornerRadius: 16))
            }
        }
        .contentShape(Rectangle())
        .background { fileDropReceiver }
        .onDrop(of: acceptedDropTypes.map(\.identifier), isTargeted: $isDropTargeted, perform: receiveDroppedProviders)
        .overlay {
            if isDropTargeted {
                RoundedRectangle(cornerRadius: 12).stroke(Color.accentColor, lineWidth: 3)
                    .padding(6).allowsHitTesting(false)
            }
        }
        .sheet(isPresented: $choosingLecture) {
            CompanionLibraryPicker { document in
                choosingLecture = false
                Task { await reader.open(backend: model.backend, documentID: document.id) }
            }
            .environmentObject(model)
        }
        .sheet(isPresented: $showingHistory) {
            CompanionHistoryPicker(reader: reader) { entry in
                showingHistory = false
                Task { await reader.open(backend: model.backend, historyID: entry.id) }
            }
            .environmentObject(model)
        }
        .task(id: model.isConnected) {
            if model.isConnected { await reader.refreshHistory(backend: model.backend) }
        }
    }

    private var header: some View {
        HStack(spacing: 16) {
            Image(systemName: "book.pages.fill").font(.system(size: 28)).foregroundStyle(.tint)
            VStack(alignment: .leading, spacing: 3) {
                Text("Thesis Companion").font(.title.weight(.semibold))
                Text("Read closely. Understand in context.").font(.callout).foregroundStyle(.secondary)
            }
            Spacer()
            Button("Recent files", systemImage: "clock") { showingHistory = true }
            Button("Lecture folders", systemImage: "folder") { choosingLecture = true }
            Button("Open PDF or PowerPoint…", systemImage: "plus") { chooseFiles() }
                .buttonStyle(.borderedProminent)
        }
        .padding(20)
        .disabled(reader.isOpening)
    }

    private var welcome: some View {
        VStack(spacing: 18) {
            Image(systemName: "doc.text.viewfinder")
                .font(.system(size: 64, weight: .light)).foregroundStyle(.tint)
            Text("A quiet space for your next big idea").font(.title2.weight(.semibold))
            Text("Drop PDF or PowerPoint files anywhere here or on the top bar. Each file opens in its own tab.")
                .foregroundStyle(.secondary).multilineTextAlignment(.center)
            HStack(spacing: 12) {
                Button("Choose files…", systemImage: "plus") { chooseFiles() }
                    .buttonStyle(.borderedProminent)
                Button("Browse lecture folders", systemImage: "folder") { choosingLecture = true }
            }
            if !reader.recentFiles.isEmpty {
                Button("Reopen a recent file", systemImage: "clock.arrow.circlepath") { showingHistory = true }
                    .buttonStyle(.plain).foregroundStyle(.tint)
            }
            HStack(spacing: 22) {
                Label("Zoom to read", systemImage: "plus.magnifyingglass")
                Label("Listen aloud", systemImage: "speaker.wave.2")
                Label("Select to explain", systemImage: "text.cursor")
            }
            .font(.callout).foregroundStyle(.secondary).padding(.top, 8)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Color(nsColor: .textBackgroundColor))
        .contentShape(Rectangle())
        .background { fileDropReceiver }
    }

    private var pageBinding: Binding<Int> {
        Binding(get: { reader.page }, set: {
            if reader.page != $0 { reader.selection = ""; reader.page = $0 }
        })
    }

    private var fileDropReceiver: some View {
        PromisedFileDropTarget(
            isTargeted: $isDropTargeted,
            onFiles: openFiles,
            onError: { reader.error = $0 }
        )
    }

    private var acceptedDropTypes: [UTType] {
        [.fileURL, .pdf] + ["ppt", "pptx"].compactMap { UTType(filenameExtension: $0) }
    }

    private func receiveDroppedProviders(_ providers: [NSItemProvider]) -> Bool {
        DroppedItemProviderLoader.load(providers, acceptedTypes: acceptedDropTypes) { urls, errors in
            if !errors.isEmpty { reader.error = errors.joined(separator: "\n") }
            openFiles(urls)
        }
    }

    private var documentTabs: some View {
        HStack(spacing: 0) {
            if reader.documents.isEmpty {
                Label(isDropTargeted ? "Release to open files" : "Drop PDF or PowerPoint files here", systemImage: "arrow.down.doc")
                    .font(.callout).foregroundStyle(isDropTargeted ? Color.accentColor : Color.secondary)
                    .padding(.horizontal, 18)
                Spacer()
            } else {
                ScrollViewReader { proxy in
                    ScrollView(.horizontal, showsIndicators: false) {
                        HStack(spacing: 4) {
                            ForEach(reader.documents) { document in
                                HStack(spacing: 8) {
                                    Button { reader.activate(document.id) } label: {
                                        HStack(spacing: 8) {
                                            Image(systemName: "doc.richtext")
                                            Text(document.name).lineLimit(1).truncationMode(.middle)
                                                .frame(maxWidth: 200)
                                        }
                                        .padding(.leading, 12).padding(.vertical, 11)
                                        .contentShape(Rectangle())
                                    }
                                    .buttonStyle(.plain)
                                    .accessibilityLabel("Open tab: \(document.name)")
                                    Button { reader.close(document.id) } label: {
                                        Image(systemName: "xmark").font(.caption.weight(.semibold))
                                            .padding(7).contentShape(Rectangle())
                                    }
                                    .buttonStyle(.plain)
                                    .help("Close \(document.name)")
                                    .accessibilityLabel("Close tab: \(document.name)")
                                    .padding(.trailing, 4)
                                }
                                .foregroundStyle(reader.document?.id == document.id ? Color.accentColor : Color.secondary)
                                .background(reader.document?.id == document.id ? Color.accentColor.opacity(0.12) : Color.clear,
                                            in: RoundedRectangle(cornerRadius: 8))
                                .overlay(alignment: .bottom) {
                                    if reader.document?.id == document.id {
                                        RoundedRectangle(cornerRadius: 2).fill(Color.accentColor).frame(height: 3)
                                    }
                                }
                                .id(document.id)
                            }
                        }
                        .padding(.horizontal, 10)
                    }
                    .onChange(of: reader.document?.id) { _, id in
                        if let id { withAnimation { proxy.scrollTo(id) } }
                    }
                }
            }
            Button { chooseFiles() } label: {
                Image(systemName: "plus").padding(12)
            }
            .buttonStyle(.plain).help("Open more files")
        }
        .frame(height: 46)
        .background(isDropTargeted ? Color.accentColor.opacity(0.10) : Color(nsColor: .controlBackgroundColor))
        .contentShape(Rectangle())
        .background { fileDropReceiver }
    }

    private func documentReader(_ document: CompanionDocument) -> some View {
        VStack(spacing: 0) {
            HStack(spacing: 10) {
                VStack(alignment: .leading, spacing: 2) {
                    Text(document.name).font(.callout.weight(.medium)).lineLimit(1).truncationMode(.middle)
                    Text("Scroll up or down to turn pages").font(.caption).foregroundStyle(.secondary)
                }
                Spacer(minLength: 0)
                Button { reader.zoom = max(0.25, reader.zoom - 0.25) } label: { Image(systemName: "minus.magnifyingglass") }
                    .help("Zoom out")
                Text("\(Int(reader.zoom * 100))%").monospacedDigit().frame(width: 45)
                Button { reader.zoom = min(4, reader.zoom + 0.25) } label: { Image(systemName: "plus.magnifyingglass") }
                    .help("Zoom in")
                Button("Fit") { reader.zoom = 1 }
            }
            .padding(12).background(.bar)
            if !document.notice.isEmpty {
                Text(document.notice).font(.caption).foregroundStyle(.secondary)
                    .frame(maxWidth: .infinity, alignment: .leading).padding(10)
            }
            CompanionPDFView(path: document.pdfPath, page: pageBinding, selection: $reader.selection, zoom: reader.zoom)
                .background(CompanionPageScrollInput(page: pageBinding, count: document.pages.count))
                .id(document.id)
                .frame(maxWidth: .infinity, maxHeight: .infinity)
            if showPageText {
                VStack(alignment: .leading, spacing: 4) {
                    Text("Page text · select any passage below").font(.caption).foregroundStyle(.secondary)
                    CompanionSelectableText(text: reader.pageText, selection: $reader.selection)
                        .id("\(document.id):\(reader.page)")
                }
                .padding(12).frame(height: 190)
            }
            Divider()
            HStack(spacing: 12) {
                Button { pageBinding.wrappedValue = max(1, reader.page - 1) } label: { Image(systemName: "chevron.left") }
                    .disabled(reader.page <= 1).help("Previous page")
                Picker("Page", selection: pageBinding) {
                    ForEach(document.pages) { Text("\($0.number) / \(document.pages.count)").tag($0.number) }
                }
                .labelsHidden().frame(width: 110)
                Button { pageBinding.wrappedValue = min(document.pages.count, reader.page + 1) } label: { Image(systemName: "chevron.right") }
                    .disabled(reader.page >= document.pages.count).help("Next page")
                Spacer(minLength: 0)
                Toggle("Page text", isOn: $showPageText).toggleStyle(.button)
                LocalVoiceControl(
                    contentID: "companion:\(document.id):\(reader.page):\(reader.selection)",
                    buttonTitle: reader.selection.isEmpty ? "Read aloud" : "Read selection",
                    text: { reader.selection.isEmpty ? reader.pageText : reader.selection },
                    nextContentID: reader.selection.isEmpty && reader.page < document.pages.count
                        ? "companion:\(document.id):\(reader.page + 1):" : nil,
                    advanceToNext: {
                        if reader.page < document.pages.count { pageBinding.wrappedValue += 1 }
                    }
                )
            }
            .controlSize(.small).padding(12).background(.bar)
        }
    }

    private var explanationPanel: some View {
        VStack(alignment: .leading, spacing: 0) {
            VStack(alignment: .leading, spacing: 12) {
                Label("Understand this document", systemImage: "sparkles").font(.headline)
                Picker("Provider", selection: config.agentProvider) {
                    Text("Local Ollama").tag("ollama")
                    Text("Codex").tag("codex")
                    Text("DeepSeek Harness").tag("dsh")
                }
                if config.wrappedValue.agentProvider == "codex" {
                    TextField("Model · blank uses account default", text: config.codexModel)
                        .textFieldStyle(.roundedBorder)
                    Picker("Reasoning", selection: config.codexReasoningEffort) {
                        Text("Low").tag("low"); Text("Medium").tag("medium")
                        Text("High").tag("high"); Text("Extra high").tag("xhigh")
                    }
                    Text("Selected text and document excerpts are sent through your signed-in Codex account.")
                        .font(.caption).foregroundStyle(.secondary)
                } else if config.wrappedValue.agentProvider == "ollama" {
                    TextField("Local model name", text: config.llmModel).textFieldStyle(.roundedBorder)
                    Text("Runs locally through Ollama. Uses the host configured in Settings.")
                        .font(.caption).foregroundStyle(.secondary)
                } else {
                    Text("Uses the model selected in DeepSeek Harness. Open Harness with the Class Knowledge plugin enabled.")
                        .font(.caption).foregroundStyle(.secondary)
                }
            }
            .padding(16)
            Divider()
            ScrollViewReader { proxy in
                ScrollView {
                    LazyVStack(alignment: .leading, spacing: 16) {
                        if reader.messages.isEmpty {
                            VStack(alignment: .leading, spacing: 10) {
                                Text("Select a passage to begin").font(.title3.weight(.semibold))
                                Text("Highlight text on the page, then ask for a clear explanation. You can also ask about the current page or the whole file.")
                                    .foregroundStyle(.secondary)
                                Text("For scans or difficult selections, open Page text.")
                                    .font(.caption).foregroundStyle(.secondary)
                            }
                            .padding(.vertical, 30)
                        }
                        ForEach(reader.messages) { message in
                            VStack(alignment: .leading, spacing: 8) {
                                Text(message.role == "user" ? "You" : "Companion")
                                    .font(.caption.weight(.semibold)).foregroundStyle(.secondary)
                                Text(message.content).textSelection(.enabled)
                                if !message.sources.isEmpty {
                                    DisclosureGroup("Document sources") {
                                        ForEach(message.sources) { source in
                                            VStack(alignment: .leading, spacing: 4) {
                                                Text("[\(source.marker)] \(source.citation)").font(.caption.weight(.semibold))
                                                Text(source.text).font(.caption).textSelection(.enabled)
                                            }
                                            .padding(.vertical, 5)
                                        }
                                    }
                                    .font(.caption)
                                }
                            }
                            .padding(13).frame(maxWidth: .infinity, alignment: .leading)
                            .background(message.role == "user" ? Color.accentColor.opacity(0.08) : Color(nsColor: .controlBackgroundColor), in: RoundedRectangle(cornerRadius: 12))
                            .id(message.id)
                        }
                        if reader.isAnswering { ProgressView("Reading document context…").font(.callout) }
                    }
                    .padding(16)
                }
                .onChange(of: reader.messages.count) { _, _ in
                    if let last = reader.messages.last { proxy.scrollTo(last.id, anchor: .bottom) }
                }
            }
            Divider()
            VStack(alignment: .leading, spacing: 10) {
                if !reader.selection.isEmpty {
                    HStack(alignment: .top) {
                        Text("“\(reader.selection)”").font(.callout).lineLimit(4)
                        Spacer(minLength: 4)
                        Button { reader.selection = "" } label: { Image(systemName: "xmark.circle.fill") }
                            .buttonStyle(.plain).help("Clear selected passage")
                    }
                    .padding(10).background(Color.accentColor.opacity(0.08), in: RoundedRectangle(cornerRadius: 8))
                }
                HStack {
                    Button("Explain simply") { send("Explain this passage in simple language, in the context of the document.") }
                    Button("Key ideas") { send("What are the key ideas in this passage or page, and how do they fit into the document?") }
                }
                .font(.caption).disabled(reader.isAnswering)
                TextField("Ask about the selection or document…", text: $reader.draft, axis: .vertical)
                    .textFieldStyle(.roundedBorder).lineLimit(2...5)
                    .onSubmit { sendPrompt() }
                HStack {
                    Text("Answers cite pages from this file.").font(.caption).foregroundStyle(.secondary)
                    Spacer()
                    Button("Ask", systemImage: "arrow.up") { sendPrompt() }
                        .buttonStyle(.borderedProminent)
                        .disabled(reader.isAnswering || reader.draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                }
            }
            .padding(16)
        }
        .background(Color(nsColor: .textBackgroundColor))
    }

    private func sendPrompt() {
        let question = reader.draft.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !question.isEmpty, !reader.isAnswering else { return }
        reader.draft = ""
        send(question)
    }

    private func send(_ question: String) {
        let chosenConfig = config.wrappedValue
        Task { await reader.ask(question, backend: model.backend, config: chosenConfig) }
    }

    private func chooseFiles() {
        let panel = NSOpenPanel()
        panel.allowedContentTypes = [.pdf, UTType(filenameExtension: "pptx")!, UTType(filenameExtension: "ppt")!]
        panel.allowsMultipleSelection = true
        if panel.runModal() == .OK { openFiles(panel.urls) }
    }

    private func openFiles(_ urls: [URL]) {
        let supported = urls.filter { $0.isFileURL && ["pdf", "ppt", "pptx"].contains($0.pathExtension.lowercased()) }
        guard !supported.isEmpty else {
            if !urls.isEmpty { reader.error = "Drop PDF, PPTX, or PPT files to open them in Thesis Companion." }
            return
        }
        Task { await reader.open(backend: model.backend, paths: supported) }
    }
}

private struct CompanionHistoryPicker: View {
    @EnvironmentObject private var model: AppModel
    @Environment(\.dismiss) private var dismiss
    @ObservedObject var reader: ThesisCompanionModel
    let choose: (CompanionRecentFile) -> Void
    @State private var search = ""

    private var filtered: [CompanionRecentFile] {
        reader.recentFiles.filter { search.isEmpty || "\($0.name) \($0.location)".localizedCaseInsensitiveContains(search) }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack {
                VStack(alignment: .leading, spacing: 4) {
                    Text("Recent files").font(.title2.weight(.semibold))
                    Text("Pick up a document you opened before.").font(.callout).foregroundStyle(.secondary)
                }
                Spacer()
                Button { Task { await reader.refreshHistory(backend: model.backend) } } label: {
                    Image(systemName: "arrow.clockwise")
                }
                .help("Refresh recent files")
                .disabled(reader.isLoadingHistory)
                Button("Done") { dismiss() }
            }
            TextField("Search recent files", text: $search).textFieldStyle(.roundedBorder)
            if let error = reader.historyError {
                Text(error).font(.callout).foregroundStyle(.red).textSelection(.enabled)
            }
            if reader.isLoadingHistory && reader.recentFiles.isEmpty {
                ProgressView("Loading recent files…").frame(maxWidth: .infinity, maxHeight: .infinity)
            } else if filtered.isEmpty {
                ContentUnavailableView(
                    search.isEmpty ? "No recent files yet" : "No matching recent files",
                    systemImage: "clock",
                    description: Text("Documents you open in Thesis Companion appear here, including files dropped from Finder.")
                )
            } else {
                List(filtered) { entry in
                    HStack(spacing: 12) {
                        Button { choose(entry) } label: {
                            HStack(spacing: 12) {
                                Image(systemName: "doc.richtext").font(.title2).foregroundStyle(.tint)
                                VStack(alignment: .leading, spacing: 4) {
                                    Text(entry.name).font(.callout.weight(.medium)).foregroundStyle(.primary)
                                    Text(entry.location).font(.caption).foregroundStyle(.secondary).lineLimit(1).truncationMode(.middle)
                                    HStack(spacing: 8) {
                                        Text(Date(timeIntervalSince1970: entry.openedAt), format: .dateTime.day().month().year().hour().minute())
                                        Text(entry.pageCount == 1 ? "1 page" : "\(entry.pageCount) pages")
                                        if !entry.available { Text("Unavailable · choose file again") }
                                    }
                                    .font(.caption2).foregroundStyle(.secondary)
                                }
                                Spacer()
                                Image(systemName: "arrow.up.right").foregroundStyle(.secondary)
                            }
                            .padding(.vertical, 7).contentShape(Rectangle())
                        }
                        .buttonStyle(.plain).disabled(!entry.available || reader.isOpening)
                        .accessibilityLabel("Reopen \(entry.name)")
                        Button { Task { await reader.forgetHistory(entry.id, backend: model.backend) } } label: {
                            Image(systemName: "xmark").font(.caption).padding(5)
                        }
                        .buttonStyle(.plain).foregroundStyle(.secondary)
                        .disabled(reader.isLoadingHistory)
                        .help("Remove from recent files")
                        .accessibilityLabel("Remove \(entry.name) from history")
                    }
                }
                .listStyle(.inset)
            }
            HStack {
                Text("History is saved on this computer.").font(.caption).foregroundStyle(.secondary)
                Spacer()
                Button("Clear history") { Task { await reader.forgetHistory(backend: model.backend) } }
                    .disabled(reader.recentFiles.isEmpty || reader.isLoadingHistory)
                    .help("Remove recent entries. Document files are kept.")
            }
        }
        .padding(24).frame(width: 720, height: 520)
        .task { await reader.refreshHistory(backend: model.backend) }
    }
}

private struct CompanionLibraryPicker: View {
    @EnvironmentObject private var model: AppModel
    @Environment(\.dismiss) private var dismiss
    var choose: (LibraryDocument) -> Void
    @State private var subjectID: String?
    @State private var folderID: String?
    @State private var folders: [LibraryFolder] = []
    @State private var documents: [LibraryDocument] = []
    @State private var search = ""
    @State private var loading = false
    @State private var error: String?

    private let rootID = "subject-root"
    private var subjects: [LibrarySubject] { model.snapshot?.subjects ?? [] }
    private var selectedSubject: LibrarySubject? { subjects.first { $0.id == subjectID } }
    private var selectedFolder: LibraryFolder? { folders.first { $0.id == folderID } }
    private var filtered: [LibraryDocument] {
        guard let folderID else { return [] }
        return documents.filter {
            $0.folderId == (folderID == rootID ? nil : folderID)
                && ["pdf", "ppt", "pptx"].contains($0.fileURL.pathExtension.lowercased())
                && (search.isEmpty || $0.originalName.localizedCaseInsensitiveContains(search))
        }.sorted { $0.originalName.localizedStandardCompare($1.originalName) == .orderedAscending }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack {
                VStack(alignment: .leading, spacing: 4) {
                    Text("Choose a lecture document").font(.title2.weight(.semibold))
                    Text("Subject → Lecture folder → File").font(.callout).foregroundStyle(.secondary)
                }
                Spacer()
                Button("Done") { dismiss() }
            }
            HStack(spacing: 0) {
                VStack(alignment: .leading, spacing: 10) {
                    Label("Subjects", systemImage: "books.vertical").font(.headline).padding(.horizontal, 10)
                    List(subjects, selection: $subjectID) { subject in
                        Label(subject.name, systemImage: "book.closed").tag(subject.id)
                    }
                    .listStyle(.inset)
                }
                .frame(width: 210)
                Divider()
                VStack(alignment: .leading, spacing: 10) {
                    Label("Lecture folders", systemImage: "folder").font(.headline).padding(.horizontal, 10)
                    if subjectID == nil {
                        placeholder("Choose a subject", symbol: "books.vertical")
                    } else if loading {
                        ProgressView("Loading folders…").frame(maxWidth: .infinity, maxHeight: .infinity)
                    } else {
                        List(selection: $folderID) {
                            Label("Subject files", systemImage: "tray").tag(rootID)
                            ForEach(folders) { folder in
                                Label(folder.name, systemImage: "folder").tag(folder.id)
                            }
                        }
                        .listStyle(.inset)
                    }
                }
                .frame(width: 240)
                Divider()
                VStack(alignment: .leading, spacing: 10) {
                    Label("Files", systemImage: "doc.richtext").font(.headline)
                    TextField("Search this folder", text: $search).textFieldStyle(.roundedBorder)
                        .disabled(folderID == nil)
                    if let error {
                        Text(error).font(.callout).foregroundStyle(.red)
                            .frame(maxWidth: .infinity, maxHeight: .infinity)
                    } else if folderID == nil {
                        placeholder("Choose a lecture folder", symbol: "folder")
                    } else if filtered.isEmpty {
                        placeholder("No PDF or PowerPoint files in this folder", symbol: "doc.text")
                    } else {
                        List(filtered) { document in
                            Button { choose(document) } label: {
                                HStack(spacing: 10) {
                                    Image(systemName: "doc.richtext").foregroundStyle(.tint)
                                    Text(document.originalName).foregroundStyle(.primary)
                                    Spacer()
                                    Image(systemName: "plus").foregroundStyle(.secondary)
                                }
                                .padding(.vertical, 7).contentShape(Rectangle())
                            }
                            .buttonStyle(.plain)
                            .help("Open \(document.originalName) in a new tab")
                        }
                        .listStyle(.inset)
                    }
                }
                .padding(.horizontal, 12).frame(maxWidth: .infinity)
            }
            .padding(.vertical, 10)
            .background(Color(nsColor: .controlBackgroundColor), in: RoundedRectangle(cornerRadius: 10))
            HStack(spacing: 6) {
                Text(selectedSubject?.name ?? "Select a subject")
                Image(systemName: "chevron.right").font(.caption2)
                Text(folderID == rootID ? "Subject files" : (selectedFolder?.name ?? "Select a lecture folder"))
            }
            .font(.caption).foregroundStyle(.secondary).lineLimit(1)
        }
        .padding(24).frame(width: 900, height: 540)
        .onAppear {
            // Start at the current library location; never mix subjects into a
            // global file list. Other subjects remain available in the first column.
            subjectID = model.selectedSubjectID
        }
        .task(id: subjectID) {
            folderID = nil
            folders = []
            documents = []
            search = ""
            error = nil
            guard let requestedSubject = subjectID else { loading = false; return }
            loading = true
            do {
                async let receivedFolders: [LibraryFolder] = model.backend.call("library.folders", params: ["subject_id": requestedSubject])
                async let receivedDocuments: [LibraryDocument] = model.backend.call("library.documents", params: ["subject_id": requestedSubject])
                let (newFolders, newDocuments) = try await (receivedFolders, receivedDocuments)
                guard !Task.isCancelled, subjectID == requestedSubject else { return }
                folders = newFolders.sorted { $0.name.localizedStandardCompare($1.name) == .orderedAscending }
                documents = newDocuments
                if requestedSubject == model.selectedSubjectID,
                   let currentFolder = model.selectedFolderID,
                   folders.contains(where: { $0.id == currentFolder }) {
                    folderID = currentFolder
                }
                loading = false
            } catch {
                guard !Task.isCancelled, subjectID == requestedSubject else { return }
                self.error = error.localizedDescription
                loading = false
            }
        }
        .onChange(of: folderID) { _, _ in search = "" }
    }

    private func placeholder(_ title: String, symbol: String) -> some View {
        VStack(spacing: 10) {
            Image(systemName: symbol).font(.title).foregroundStyle(.tertiary)
            Text(title).font(.callout).foregroundStyle(.secondary).multilineTextAlignment(.center)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

/// Use the Library's gesture routing while preserving panning within zoomed PDFs.
/// A completed gesture turns at most one page; trackpad momentum cannot skip pages.
private struct CompanionPageScrollInput: View {
    @Binding var page: Int
    let count: Int
    @State private var pull: CGFloat = 0
    private let threshold: CGFloat = 118

    var body: some View {
        PresentationWheelInput(
            onDelta: { pull = min(threshold * 1.2, max(-threshold * 1.2, pull + $0)) },
            onQuiet: {
                let step = pull > 0 ? 1 : -1
                let turn = abs(pull) >= threshold && (1...count).contains(page + step)
                pull = 0
                if turn { page += step }
            },
            onCancel: { pull = 0 },
            scrollContentFirst: true
        )
        .onChange(of: page) { _, _ in pull = 0 }
    }
}

/// PDFKit preserves the real PDF text layer, native selection and trackpad zoom.
private struct CompanionPDFView: NSViewRepresentable {
    let path: String
    @Binding var page: Int
    @Binding var selection: String
    let zoom: CGFloat

    func makeCoordinator() -> Coordinator { Coordinator(self) }

    func makeNSView(context: Context) -> CompanionReaderPDFView {
        let view = CompanionReaderPDFView()
        view.displayMode = .singlePage
        view.displaysPageBreaks = true
        view.backgroundColor = NSColor.windowBackgroundColor
        view.document = PDFDocument(url: URL(fileURLWithPath: path))
        view.autoScales = true
        context.coordinator.view = view
        NotificationCenter.default.addObserver(context.coordinator, selector: #selector(Coordinator.pageChanged), name: .PDFViewPageChanged, object: view)
        NotificationCenter.default.addObserver(context.coordinator, selector: #selector(Coordinator.selectionChanged), name: .PDFViewSelectionChanged, object: view)
        return view
    }

    func updateNSView(_ view: CompanionReaderPDFView, context: Context) {
        context.coordinator.parent = self
        if let target = view.document?.page(at: page - 1), view.currentPage !== target { view.go(to: target) }
        if selection.isEmpty, view.currentSelection != nil { view.clearSelection() }
        view.requestedZoom = zoom
    }

    static func dismantleNSView(_ view: CompanionReaderPDFView, coordinator: Coordinator) {
        NotificationCenter.default.removeObserver(coordinator)
    }

    final class Coordinator: NSObject {
        var parent: CompanionPDFView
        weak var view: PDFView?
        init(_ parent: CompanionPDFView) { self.parent = parent }
        @objc func pageChanged() {
            guard let view, let current = view.currentPage, let document = view.document else { return }
            let number = document.index(for: current) + 1
            DispatchQueue.main.async { [weak self] in
                guard let self, self.parent.page != number else { return }
                self.parent.page = number
                self.parent.selection = ""
            }
        }
        @objc func selectionChanged() {
            let text = view?.currentSelection?.string ?? ""
            DispatchQueue.main.async { [weak self] in self?.parent.selection = text }
        }
    }
}

/// A newly mounted PDF view has no final frame during updateNSView. Apply zoom
/// after layout so restoring a tab cannot fit its page into a temporary tiny frame.
private final class CompanionReaderPDFView: PDFView {
    var requestedZoom: CGFloat = 1 {
        didSet { if requestedZoom != oldValue { needsLayout = true } }
    }
    private var appliedZoom: CGFloat?
    private var fittedSize = CGSize.zero

    override func layout() {
        super.layout()
        guard bounds.width > 100, bounds.height > 100,
              appliedZoom != requestedZoom || fittedSize != bounds.size else { return }
        appliedZoom = requestedZoom
        fittedSize = bounds.size
        autoScales = true
        layoutDocumentView()
        let fit = scaleFactorForSizeToFit
        if requestedZoom != 1 {
            autoScales = false
            scaleFactor = fit * requestedZoom
        }
    }
}

/// Scans and converted slides also expose their full extracted text for selection.
private struct CompanionSelectableText: NSViewRepresentable {
    let text: String
    @Binding var selection: String
    func makeCoordinator() -> Coordinator { Coordinator(self) }
    func makeNSView(context: Context) -> NSScrollView {
        let scroll = NSTextView.scrollableTextView()
        let view = scroll.documentView as! NSTextView
        view.isEditable = false
        view.isSelectable = true
        view.font = .systemFont(ofSize: 16)
        view.textContainerInset = NSSize(width: 6, height: 6)
        view.string = text
        view.delegate = context.coordinator
        return scroll
    }
    func updateNSView(_ scroll: NSScrollView, context: Context) {
        context.coordinator.parent = self
        guard let view = scroll.documentView as? NSTextView else { return }
        if view.string != text { view.string = text }
        if selection.isEmpty, view.selectedRange().length > 0 { view.setSelectedRange(NSRange(location: 0, length: 0)) }
    }
    final class Coordinator: NSObject, NSTextViewDelegate {
        var parent: CompanionSelectableText
        init(_ parent: CompanionSelectableText) { self.parent = parent }
        func textViewDidChangeSelection(_ notification: Notification) {
            guard let view = notification.object as? NSTextView else { return }
            let range = view.selectedRange()
            let string = view.string as NSString
            let selected = range.location + range.length <= string.length ? string.substring(with: range) : ""
            DispatchQueue.main.async { [weak self] in self?.parent.selection = selected }
        }
    }
}

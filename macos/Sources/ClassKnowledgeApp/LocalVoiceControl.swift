import AVKit
import SwiftUI

/// Shared offline neural narration control for slide notes and PDFs.
/// The model and text stay on the local machine; only the initial voice download uses the network.
struct LocalVoiceControl: View {
    @EnvironmentObject private var model: AppModel

    let contentID: String
    let buttonTitle: String
    let text: () -> String
    var nextContentID: String? = nil
    var advanceToNext: (() -> Void)? = nil

    @State private var presenting = false
    @State private var options: VoiceOptions?
    @State private var chosenVoice = ""
    @State private var isLoading = false
    @State private var isInstalling = false
    @State private var isGenerating = false
    @State private var player: AVPlayer?
    @State private var outputURL: URL?
    @State private var sequence = NarrationSequence()
    @State private var errorMessage: String?
    @State private var generationTask: Task<Void, Never>?

    var body: some View {
        HStack(spacing: 6) {
            voiceButton
            if isGenerating || player != nil {
                Button("Stop narration", systemImage: "stop.fill") { clearAudio() }
                    .labelStyle(.iconOnly)
                    .buttonStyle(.bordered)
            }
        }
        .onChange(of: contentID) { _, newValue in
            let continueNarration = sequence.contentChanged(to: newValue)
            clearAudio()
            if continueNarration { startGeneration() }
        }
        .onChange(of: chosenVoice) { _, _ in clearAudio() }
        .onDisappear { clearAudio() }
        .onReceive(NotificationCenter.default.publisher(for: AVPlayerItem.didPlayToEndTimeNotification)) { notification in
            guard let item = notification.object as? AVPlayerItem,
                  item === player?.currentItem else { return }
            let continueNarration = sequence.finished(nextContentID: nextContentID)
            clearAudio(resetSequence: false)
            if continueNarration, let advanceToNext {
                advanceToNext()
            }
        }
        .onReceive(NotificationCenter.default.publisher(for: AVPlayerItem.failedToPlayToEndTimeNotification)) { notification in
            guard let item = notification.object as? AVPlayerItem,
                  item === player?.currentItem else { return }
            clearAudio()
            errorMessage = "Narration playback failed. Start speaking again to retry."
        }
    }

    private var voiceButton: some View {
        Button {
            presenting = true
        } label: {
            Label(buttonTitle, systemImage: "speaker.wave.2")
        }
        .buttonStyle(.bordered)
        .popover(isPresented: $presenting, arrowEdge: .bottom) {
            VStack(alignment: .leading, spacing: 12) {
                Text("Offline narration")
                    .font(.headline)
                Text("Kokoro and Piper run on this computer. The initial voice download requires internet access.")
                    .font(.caption)
                    .foregroundStyle(.secondary)

                if isLoading {
                    ProgressView("Checking installed voices…")
                }

                if let errorMessage {
                    Text(errorMessage)
                        .font(.caption)
                        .foregroundStyle(.red)
                        .textSelection(.enabled)
                }

                if let options {
                    if !options.voices.contains(where: { $0.hasPrefix("kokoro/") }) {
                        Text("Try Kokoro for more natural English or Mandarin narration. One-time model download; about 400 MB on disk.")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                        Button {
                            Task { await installNaturalVoices() }
                        } label: {
                            if isInstalling {
                                ProgressView().controlSize(.small)
                            } else {
                                Label("Install natural voices (Kokoro)", systemImage: "arrow.down.circle")
                            }
                        }
                        .disabled(isInstalling || isGenerating)
                    }
                    if options.voices.isEmpty {
                        Text(options.setupMessage.isEmpty
                             ? "No local voices installed."
                             : options.setupMessage)
                            .font(.callout)
                            .textSelection(.enabled)

                        if !options.setupMessage.contains("runtime is not installed") {
                            Button {
                                Task { await installEnglishVoice() }
                            } label: {
                                if isInstalling {
                                    ProgressView().controlSize(.small)
                                } else {
                                    Label("Install English voice", systemImage: "arrow.down.circle")
                                }
                            }
                            .disabled(isInstalling || isGenerating)
                        } else {
                            Text("Run: .venv/bin/python -m pip install -r requirements.txt")
                                .font(.caption.monospaced())
                                .textSelection(.enabled)
                        }
                    } else {
                        Picker("Installed voice", selection: $chosenVoice) {
                            ForEach(options.voices, id: \.self) { voice in
                                Text(voiceLabel(voice)).tag(voice)
                            }
                        }
                        .pickerStyle(.menu)
                        .disabled(isGenerating || isInstalling)

                        Button {
                            startGeneration()
                        } label: {
                            if isGenerating {
                                ProgressView().controlSize(.small)
                            } else {
                                Label("Generate and play", systemImage: "play.fill")
                            }
                        }
                        .disabled(isGenerating || isInstalling || chosenVoice.isEmpty)

                        if let player {
                            NativeMediaPlayer(player: player)
                                .frame(height: 82)
                            Button("Stop and clear audio", systemImage: "stop.fill") {
                                clearAudio()
                            }
                        }
                        Text("Choose a voice matching the language of the displayed text.")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                        if advanceToNext != nil && nextContentID != nil {
                            Text("When narration finishes, the next page plays automatically. Stop or change pages to end continuous narration.")
                                .font(.caption)
                                .foregroundStyle(.secondary)
                        }
                    }
                }
            }
            .padding(16)
            .frame(width: 360)
            .task { await refreshVoices() }
        }
    }

    private func refreshVoices() async {
        isLoading = true
        defer { isLoading = false }
        do {
            let received = try await model.availableVoices()
            options = received
            if !received.voices.contains(chosenVoice) {
                chosenVoice = received.voices.first ?? ""
            }
            errorMessage = nil
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    private func installEnglishVoice() async {
        isInstalling = true
        errorMessage = nil
        defer { isInstalling = false }
        do {
            let received = try await model.installDefaultVoice()
            options = received
            chosenVoice = received.voices.contains("en_US-lessac-medium")
                ? "en_US-lessac-medium" : (received.voices.first ?? "")
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    private func voiceLabel(_ voice: String) -> String {
        guard voice.hasPrefix("kokoro/") else { return "Piper · \(voice)" }
        let name = String(voice.dropFirst("kokoro/".count))
        let language = name.hasPrefix("z") ? "Mandarin"
            : (name.hasPrefix("b") ? "British English" : "US English")
        let speaker = name.split(separator: "_").last.map(String.init) ?? name
        return "Kokoro · \(speaker.capitalized) · \(language)"
    }

    private func installNaturalVoices() async {
        isInstalling = true
        errorMessage = nil
        defer { isInstalling = false }
        do {
            let received = try await model.installNaturalVoice()
            options = received
            chosenVoice = received.voices.first ?? ""
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    private func startGeneration() {
        clearAudio()
        generationTask = Task { await generate() }
    }

    private func generate() async {
        guard !Task.isCancelled else { return }
        let spoken = text().trimmingCharacters(in: .whitespacesAndNewlines)
        guard !spoken.isEmpty else {
            errorMessage = "This document has no readable text to narrate."
            return
        }
        // A single huge WAV would overwhelm the JSON bridge and macOS player.
        // Reject oversized requests explicitly instead of silently clipping speech.
        guard spoken.count <= 20_000 else {
            errorMessage = "This document contains \(spoken.count) characters. For reliable local playback, narrate a shorter section (up to 20,000 characters)."
            return
        }
        guard !chosenVoice.isEmpty else {
            errorMessage = "Install and select a local voice first."
            return
        }

        let currentRequest = sequence.start()
        isGenerating = true
        errorMessage = nil
        defer {
            if sequence.contains(currentRequest) { isGenerating = false }
        }
        do {
            let url = try await model.synthesizeVoice(spoken, voice: chosenVoice)
            guard !Task.isCancelled, sequence.generated(currentRequest) else {
                try? FileManager.default.removeItem(at: url)
                return
            }
            outputURL = url
            let audioPlayer = AVPlayer(url: url)
            player = audioPlayer
            audioPlayer.play()
        } catch {
            if !Task.isCancelled, sequence.contains(currentRequest) {
                errorMessage = error.localizedDescription
                isGenerating = false
                sequence.stop()
            }
        }
    }

    private func clearAudio(resetSequence: Bool = true) {
        if resetSequence { sequence.stop() }
        generationTask?.cancel()
        generationTask = nil
        isGenerating = false
        player?.pause()
        player = nil
        if let outputURL {
            try? FileManager.default.removeItem(at: outputURL)
            self.outputURL = nil
        }
    }
}

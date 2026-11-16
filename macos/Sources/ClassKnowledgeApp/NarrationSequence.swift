import Foundation

/// Authorize continuation only after the current narration finishes naturally.
struct NarrationSequence {
    private enum Phase {
        case stopped
        case generating(UUID)
        case playing(UUID)
        case advancing(String)
    }

    private var phase: Phase = .stopped

    mutating func start() -> UUID {
        let request = UUID()
        phase = .generating(request)
        return request
    }

    func contains(_ request: UUID) -> Bool {
        switch phase {
        case .generating(let current), .playing(let current): return current == request
        default: return false
        }
    }

    mutating func generated(_ request: UUID) -> Bool {
        guard case .generating(let current) = phase, current == request else { return false }
        phase = .playing(request)
        return true
    }

    mutating func finished(nextContentID: String?) -> Bool {
        guard case .playing = phase else { return false }
        phase = nextContentID.map(Phase.advancing) ?? .stopped
        return nextContentID != nil
    }

    mutating func contentChanged(to contentID: String) -> Bool {
        defer { stop() }
        guard case .advancing(let expected) = phase else { return false }
        return contentID == expected
    }

    mutating func stop() { phase = .stopped }
}

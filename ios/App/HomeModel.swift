import SwiftUI
import Network

@MainActor
final class HomeModel: ObservableObject {
    @Published private(set) var gateway: Gateway?
    @Published private(set) var demo = false
    @Published private(set) var online = false
    @Published private(set) var busy = false
    @Published private(set) var connection = "尚未連線"
    @Published private(set) var message = ""
    @Published var setupError = ""
    private let monitor = NWPathMonitor()
    private var needsCheck = false

    var configured: Bool { gateway != nil || demo }

    init() {
        do {
            if let token = try TokenStore.load() { gateway = Gateway(token: token) }
        } catch { setupError = Failure.storage.rawValue }
        monitor.pathUpdateHandler = { [weak self] _ in
            Task { @MainActor in self?.refresh() }
        }
        monitor.start(queue: DispatchQueue(label: "Home.Network"))
    }

    deinit { monitor.cancel() }

    func finish() {
        busy = false
        if needsCheck {
            needsCheck = false
            refresh()
        }
    }

    func test(_ token: String) async -> Bool {
        guard !busy else { return false }
        busy = true
        defer { finish() }
        setupError = ""
        do {
            try await Gateway(token: token).check()
            return true
        } catch {
            setupError = (error as? Failure ?? .unavailable).rawValue
            return false
        }
    }

    func connect(_ token: String) -> Bool {
        do { try TokenStore.save(token) }
        catch {
            setupError = Failure.storage.rawValue
            return false
        }
        gateway = Gateway(token: token)
        demo = false
        message = ""
        refresh()
        return true
    }

    func startDemo() {
        demo = true
        online = true
        connection = "示範模式 · 模擬控制器"
        message = ""
        setupError = ""
    }

    func clear() {
        if !demo {
            do { try TokenStore.clear() }
            catch {
                connection = Failure.storage.rawValue
                return
            }
        }
        gateway = nil
        demo = false
        online = false
        connection = "尚未連線"
        setupError = ""
        message = ""
    }

    func refresh() {
        guard let gateway else { return }
        guard !busy else { needsCheck = true; return }
        busy = true
        online = false
        connection = "測試連線中…"
        Task {
            defer { finish() }
            do {
                try await gateway.check()
                online = true
                connection = "控制器在線"
            } catch {
                connection = (error as? Failure ?? .unavailable).rawValue
            }
        }
    }

    func send(_ action: LightAction) {
        guard online, !busy else { return }
        busy = true
        message = "發送中…"
        Task {
            defer { finish() }
            if demo {
                try? await Task.sleep(for: .milliseconds(400))
                message = "示範 · " + action.feedback
                return
            }
            guard let gateway else { return }
            do {
                try await gateway.send(action)
                message = action.feedback
            } catch {
                let failure = error as? Failure ?? .uncertain
                message = failure.rawValue
                if failure != .rejected {
                    online = false
                    connection = failure == .uncertain ? "請重新測試連線" : failure.rawValue
                }
            }
        }
    }
}

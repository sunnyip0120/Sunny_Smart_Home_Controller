import Foundation
import Security

enum LightAction: String {
    case power = "power_toggle"
    case night = "night_light"
    case color = "color_temp_cycle"

    var feedback: String {
        switch self {
        case .power: return "已發送開關指令"
        case .night: return "已發送小夜燈指令"
        case .color: return "已發送色溫指令"
        }
    }
}

enum TokenStore {
    static var query: [String: Any] {
        [kSecClass as String: kSecClassGenericPassword,
         kSecAttrService as String: "com.sunnyipcloud.SunnySmartHome",
         kSecAttrAccount as String: Gateway.host]
    }

    static func load() throws -> String? {
        var options = query
        options[kSecReturnData as String] = true
        var result: CFTypeRef?
        let status = SecItemCopyMatching(options as CFDictionary, &result)
        if status == errSecItemNotFound { return nil }
        guard status == errSecSuccess, let data = result as? Data,
              let token = String(data: data, encoding: .utf8) else { throw Failure.storage }
        return token
    }

    static func save(_ token: String) throws {
        let fields: [String: Any] = [
            kSecValueData as String: Data(token.utf8),
            kSecAttrAccessible as String: kSecAttrAccessibleWhenUnlockedThisDeviceOnly
        ]
        var status = SecItemUpdate(query as CFDictionary, fields as CFDictionary)
        if status == errSecItemNotFound {
            let item = query.merging(fields) { _, new in new }
            status = SecItemAdd(item as CFDictionary, nil)
        }
        guard status == errSecSuccess else { throw Failure.storage }
    }

    static func clear() throws {
        let status = SecItemDelete(query as CFDictionary)
        guard status == errSecSuccess || status == errSecItemNotFound else { throw Failure.storage }
    }
}

enum Failure: String, Error {
    case storage = "無法存取鑰匙圈，請解鎖後再試"
    case unauthorized = "權杖無效，請重新設定"
    case offline = "閘道已連線，控制器離線"
    case rejected = "指令未獲接受"
    case unavailable = "無法連到閘道，請檢查網絡後重試"
    case uncertain = "無法確認是否已發送"
}

private final class NoRedirect: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask,
                    willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest,
                    completionHandler: @escaping (URLRequest?) -> Void) {
        completionHandler(nil)
    }
}

struct Gateway {
    static let host = "smarthome.sunnyipcloud.com"
    static let address = "https://" + host
    private static let session = URLSession(configuration: .ephemeral, delegate: NoRedirect(), delegateQueue: nil)
    let token: String

    static func isValidToken(_ token: String) -> Bool {
        token.utf8.count == 64 && token.utf8.allSatisfy { (48...57).contains($0) || (97...102).contains($0) }
    }

    private struct Health: Decodable { let controller_online: Bool }
    private struct Receipt: Decodable {
        let request_id: String
        let status: String
    }
    private struct Command: Encodable {
        let request_id: String
        let action: String
    }

    private func call<T: Decodable>(_ path: String, command: Command? = nil) async throws -> T {
        let url = URL(string: Self.address + "/v1/" + path)!
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 5)
        request.setValue("Bearer " + token, forHTTPHeaderField: "Authorization")
        if let command {
            request.httpMethod = "POST"
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = try JSONEncoder().encode(command)
        }
        let (data, response) = try await Self.session.data(for: request)
        switch (response as? HTTPURLResponse)?.statusCode ?? 0 {
        case 200...299: return try JSONDecoder().decode(T.self, from: data)
        case 401, 403: throw Failure.unauthorized
        case 400, 409, 429: throw Failure.rejected
        case 503 where command != nil: throw Failure.offline
        default: throw Failure.unavailable
        }
    }

    func check() async throws {
        let health: Health = try await call("status")
        guard health.controller_online else { throw Failure.offline }
    }

    func send(_ action: LightAction) async throws {
        let id = UUID().uuidString
        let path = "lights/room/actions"
        let command = Command(request_id: id, action: action.rawValue)
        do {
            let result: Receipt = try await call(path, command: command)
            if result.request_id == id && result.status == "ir_sent" { return }
        } catch let failure as Failure where failure != .unavailable {
            throw failure
        } catch {
            // The command may already have run. Only read the original receipt.
        }
        for delay in [400, 1000, 1600] {
            try await Task.sleep(for: .milliseconds(delay))
            guard let receipt: Receipt = try? await call(path + "/" + id),
                  receipt.request_id == id else { break }
            if receipt.status == "ir_sent" { return }
            if receipt.status != "pending" { break }
        }
        throw Failure.uncertain
    }
}

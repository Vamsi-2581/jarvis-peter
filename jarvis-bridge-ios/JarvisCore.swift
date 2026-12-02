import Foundation

/// Real client for JARVIS Desktop Core.
/// Talks to /device/register + /device/heartbeat.
/// No fake values — only sends what HealthBridge actually reads.
final class JarvisCore: ObservableObject {
    static let shared = JarvisCore()

    @Published var coreURL: String = UserDefaults.standard.string(forKey: "jarvis_core_url")
        ?? ""
    @Published var status: String = "NOT REGISTERED"
    @Published var sessionToken: String = ""
    @Published var clientToken: String = ""

    private var timer: Timer?

    func saveCoreURL(_ url: String) {
        coreURL = url.trimmingCharacters(in: .whitespacesAndNewlines)
        UserDefaults.standard.set(coreURL, forKey: "jarvis_core_url")
    }

    /// Register this iPhone as a real device node.
    func register() {
        guard let u = URL(string: coreURL + "/device/register") else {
            status = "BAD URL"; return
        }
        var req = URLRequest(url: u)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        let body: [String: Any] = [
            "kind": "phone",
            "device_name": UIDevice.current.name,
            "client_url": coreURL + "/client.html"
        ]
        req.httpBody = try? JSONSerialization.data(withJSONObject: body)

        URLSession.shared.dataTask(with: req) { data, resp, err in
            if let err = err { DispatchQueue.main.async { self.status = "ERR: \(err.localizedDescription)" }; return }
            guard let data = data,
                  let j = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                DispatchQueue.main.async { self.status = "NO RESPONSE" }; return
            }
            let st = j["session_token"] as? String ?? ""
            let ct = j["client_token"] as? String ?? ""
            DispatchQueue.main.async {
                self.sessionToken = st
                self.clientToken = ct
                self.status = st.isEmpty ? "REGISTER FAILED" : "ONLINE"
                self.startHeartbeat()
            }
        }.resume()
    }

    /// Push REAL health data to core every 15s.
    private func startHeartbeat() {
        timer?.invalidate()
        timer = Timer.scheduledTimer(withTimeInterval: 15, repeats: true) { _ in
            self.sendHeartbeat()
        }
        sendHeartbeat() // immediate
    }

    private func sendHeartbeat() {
        guard !sessionToken.isEmpty,
              let u = URL(string: coreURL + "/device/heartbeat") else { return }
        var req = URLRequest(url: u)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.setValue("Bearer " + sessionToken, forHTTPHeaderField: "Authorization")

        let health = HealthBridge.shared.snapshot()
        var body: [String: Any] = [
            "online": true,
            "battery": ["percent": health.phoneBattery],
            "network": health.networkType
        ]
        // relayed Apple Watch (REAL, from HealthKit)
        if let watch = health.watch {
            var child: [String: Any] = [
                "device_id": watch.id,
                "device_name": watch.name,
                "heart_rate": watch.heartRate
            ]
            if let wb = watch.battery { child["battery"] = ["percent": wb] }
            body["children"] = [child]
        }
        req.httpBody = try? JSONSerialization.data(withJSONObject: body)

        URLSession.shared.dataTask(with: req) { _, _, err in
            DispatchQueue.main.async {
                self.status = err == nil ? "ONLINE (synced)" : "SYNC ERR"
            }
        }.resume()
    }
}

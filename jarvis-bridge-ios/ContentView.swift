import SwiftUI

struct ContentView: View {
    @StateObject private var core = JarvisCore.shared
    @StateObject private var health = HealthBridge.shared
    @State private var urlText: String = ""
    @State private var permissionGranted = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                Text("JARVIS BRIDGE").font(.largeTitle.bold()).foregroundColor(.red)
                Text("Real HealthKit → Desktop Core sync").font(.caption).foregroundColor(.gray)

                // Core URL
                Section("DESKTOP CORE URL") {
                    TextField("https://...trycloudflare.com", text: $urlText)
                        .textFieldStyle(.roundedBorder)
                        .autocapitalization(.none)
                    Button("SAVE & REGISTER") {
                        core.saveCoreURL(urlText)
                        core.register()
                    }.buttonStyle(.borderedProminent)
                }

                // Status
                HStack {
                    Circle().fill(core.status.contains("ONLINE") ? .green : .red)
                        .frame(width: 12, height: 12)
                    Text(core.status).font(.headline)
                }

                // Health permission
                Section("HEALTHKIT (REAL DATA)") {
                    Button(permissionGranted ? "✅ Granted" : "ALLOW HEALTH ACCESS") {
                        health.requestPermission { ok in permissionGranted = ok }
                    }.buttonStyle(.bordered)
                    if permissionGranted {
                        let s = health.snapshot()
                        Label("Phone battery: \(Int(s.phoneBattery))%", systemImage: "battery.100")
                        Label("Network: \(s.networkType)", systemImage: "wifi")
                        if let w = s.watch {
                            Label("Watch HR: \(Int(w.heartRate)) bpm", systemImage: "heart.fill")
                            if let wb = w.battery {
                                Label("Watch battery: \(Int(wb))%", systemImage: "battery.25")
                            } else {
                                Text("Watch battery: — (Apple blocks app access)").font(.caption).foregroundColor(.orange)
                            }
                        } else {
                            Text("Watch: no HR sample yet (wear watch + wait)").font(.caption).foregroundColor(.gray)
                        }
                    }
                }

                Text("Honest note: Apple does NOT let apps read Watch battery %. Only HR (if worn) is real.").font(.caption2).foregroundColor(.gray)
            }.padding()
        }
        .onAppear {
            urlText = core.coreURL
            // auto-register if we already have a saved URL from a previous launch
        }
    }
}

import SwiftUI

private let amber = Color(red: 1, green: 0.71, blue: 0.26)
private let tile = Color(red: 0.97, green: 0.955, blue: 0.93)

@main
struct SunnySmartHome: App {
    @StateObject private var home = HomeModel()
    @Environment(\.scenePhase) private var phase

    var body: some Scene {
        WindowGroup {
            Group {
                if home.configured {
                    NavigationStack { RemoteView() }
                } else {
                    NavigationStack { SetupView(replacing: false) }
                }
            }
            .environmentObject(home)
            .preferredColorScheme(.light)
            .tint(.black)
            .onChange(of: phase) { _, value in
                if value == .active { home.refresh() }
            }
        }
    }
}

private struct Panel: ButtonStyle {
    var primary = false
    @Environment(\.isEnabled) var enabled
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.title3.bold())
            .frame(maxWidth: .infinity, minHeight: 64)
            .padding(.vertical, 5)
            .background(primary ? amber : tile, in: RoundedRectangle(cornerRadius: 21))
            .foregroundStyle(.black)
            .opacity(enabled ? (configuration.isPressed ? 0.65 : 1) : 0.45)
            .contentShape(Rectangle())
    }
}

private struct RemoteView: View {
    @EnvironmentObject var home: HomeModel
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 20) {
                Text("房間電燈").font(.largeTitle.bold())
                HStack {
                    Circle().fill(home.demo ? .orange : (home.online ? Color.green : Color.gray))
                        .frame(width: 13, height: 13)
                    Text(home.connection)
                    Spacer()
                    if !home.online && !home.busy {
                        Button("重試") { home.refresh() }.underline()
                    }
                }
                Image(systemName: "lamp.ceiling")
                    .font(.system(size: 94, weight: .thin))
                    .foregroundStyle(.secondary)
                    .frame(maxWidth: .infinity, minHeight: 150)
                    .accessibilityHidden(true)
                VStack(spacing: 16) {
                    Button { home.send(.power) } label: {
                        Label("切換開關", systemImage: "power")
                            .font(.title2.bold()).padding(.vertical, 20)
                    }
                    .buttonStyle(Panel(primary: true))
                    HStack(spacing: 12) {
                        Button { home.send(.night) } label: {
                            VStack(spacing: 13) {
                                Image(systemName: "moon").font(.largeTitle)
                                Text("小夜燈")
                            }.padding(.vertical, 23)
                        }
                        Button { home.send(.color) } label: {
                            VStack(spacing: 13) {
                                HStack(spacing: -12) {
                                    Circle().fill(amber.opacity(0.6))
                                    Circle().fill(Color.blue.opacity(0.18))
                                }.frame(width: 62, height: 37)
                                Text("切換色溫")
                            }.padding(.vertical, 23)
                        }
                    }.buttonStyle(Panel())
                }.disabled(!home.online || home.busy)
                VStack(alignment: .leading, spacing: 6) {
                    Text("指令狀態").font(.headline)
                    Text(home.message.isEmpty ? "尚未發送指令" : home.message)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding().background(tile, in: RoundedRectangle(cornerRadius: 16))
            }.padding(20)
        }
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItem(placement: .topBarLeading) { Text("Sunny Smart Home").font(.headline) }
            ToolbarItem(placement: .topBarTrailing) {
                NavigationLink { SettingsView() } label: {
                    Image(systemName: "gearshape").accessibilityLabel("設定")
                }
            }
        }
    }
}

private struct SetupView: View {
    let replacing: Bool
    @EnvironmentObject var home: HomeModel
    @Environment(\.dismiss) var dismiss
    @State private var token = ""
    @State private var reveal = false
    @State private var verified = false
    @State private var testing = false

    private var trimmedToken: String {
        token.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 18) {
                Text("伺服器網址").font(.headline)
                Text(verbatim: Gateway.address).minimumScaleFactor(0.75).lineLimit(1)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding().overlay(RoundedRectangle(cornerRadius: 12).stroke(.gray.opacity(0.4)))
                Text("手機專用權杖").font(.headline)
                HStack {
                    Group {
                        if reveal { TextField("輸入權杖", text: $token) }
                        else { SecureField("輸入權杖", text: $token) }
                    }
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                    .onChange(of: token) { _, _ in
                        verified = false
                        home.setupError = ""
                    }
                    Button { reveal.toggle() } label: {
                        Image(systemName: reveal ? "eye.slash" : "eye")
                            .accessibilityLabel(reveal ? "隱藏權杖" : "顯示權杖")
                    }
                }.padding().overlay(RoundedRectangle(cornerRadius: 12).stroke(.gray.opacity(0.4)))
                if !trimmedToken.isEmpty && !Gateway.isValidToken(trimmedToken) {
                    Text("權杖應為 64 個字元，只包含數字和小寫字母 a 至 f。")
                        .font(.footnote).foregroundStyle(.secondary)
                }
                Button(testing ? "測試連線中…" : "測試連線") {
                    testing = true
                    verified = false
                    Task {
                        verified = await home.test(trimmedToken)
                        testing = false
                    }
                }
                .buttonStyle(Panel(primary: true))
                .disabled(!Gateway.isValidToken(trimmedToken) || home.busy)
                if verified {
                    Label("連線成功", systemImage: "checkmark.circle.fill")
                        .foregroundStyle(.green).frame(maxWidth: .infinity)
                }
                if !home.setupError.isEmpty { Text(home.setupError).foregroundStyle(.red) }
                Button(replacing ? "儲存權杖" : "完成設定") {
                    if home.connect(trimmedToken), replacing { dismiss() }
                }.buttonStyle(Panel()).disabled(!verified || home.busy)
                #if DEBUG
                if !replacing {
                    Button("離線示範") { home.startDemo() }
                        .frame(maxWidth: .infinity).padding()
                }
                #endif
            }.padding(20).disabled(testing)
        }
        .navigationTitle(replacing ? "更換權杖" : "首次設定")
        .navigationBarBackButtonHidden(testing)
    }
}

private struct SettingsView: View {
    @EnvironmentObject var home: HomeModel
    @State private var confirming = false
    var body: some View {
        Form {
            Section {
                VStack(alignment: .leading, spacing: 6) {
                    Text("伺服器網址")
                    Text(verbatim: Gateway.host).foregroundStyle(.secondary)
                }
                if !home.demo {
                    Button("重新測試連線") { home.refresh() }
                }
            } footer: { Text(home.connection) }
            Section {
                if home.demo {
                    Button("結束示範") { home.clear() }
                } else {
                    NavigationLink("更換權杖") { SetupView(replacing: true) }
                    Button("清除本機權杖", role: .destructive) { confirming = true }
                }
            }
        }
        .disabled(home.busy)
        .navigationTitle("設定")
        .navigationBarTitleDisplayMode(.large)
        .confirmationDialog("清除後需要重新設定這部手機。", isPresented: $confirming, titleVisibility: .visible) {
            Button("清除本機權杖", role: .destructive) { home.clear() }
            Button("取消", role: .cancel) {}
        }
    }
}

// Copyright (c) 2026 [OWNER NAME]. All rights reserved.
import SwiftUI
import AVFoundation

struct Turn: Identifiable {
    let id = UUID()
    let user: Bool
    let text: String
}

enum Pane: String, CaseIterable {
    case chat = "Conversation", library = "Library", settings = "Parameters"
    var icon: String {
        switch self {
        case .chat: return "bubble.left.and.bubble.right"
        case .library: return "books.vertical"
        case .settings: return "slider.horizontal.3"
        }
    }
}

enum Worker {
    static func run(_ script: String, _ args: [String] = [], input: Data = Data()) async throws -> String {
        try await Task.detached {
            guard let file = Bundle.main.url(forResource: script, withExtension: "py") else {
                throw failure("A component is missing from the app bundle.")
            }
            let process = Process(), output = Pipe(), source = Pipe(), errors = Pipe()
            process.executableURL = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("OpenJarvis/.venv/bin/python")
            process.arguments = [file.path] + args
            process.standardInput = source
            process.standardOutput = output
            process.standardError = errors
            try process.run()
            let errorTask = Task.detached { errors.fileHandleForReading.readDataToEndOfFile() }
            try source.fileHandleForWriting.write(contentsOf: input)
            try source.fileHandleForWriting.close()
            let data = output.fileHandleForReading.readDataToEndOfFile()
            process.waitUntilExit()
            let diagnostics = await errorTask.value
            guard process.terminationStatus == 0 else {
                let last = String(decoding: diagnostics, as: UTF8.self).split(separator: "\n").last
                throw failure(last.map(String.init) ?? "Jarvis could not complete this request.")
            }
            return String(decoding: data, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
        }.value
    }
    static func failure(_ message: String) -> NSError {
        NSError(domain: "Jarvis", code: 1, userInfo: [NSLocalizedDescriptionKey: message])
    }
}

@MainActor final class Conversation: NSObject, ObservableObject, AVAudioRecorderDelegate {
    @Published var pane = Pane.chat
    @Published var turns: [Turn] = []
    @Published var draft = ""
    @Published var notice = ""
    @Published var library = ""
    @Published var busy = false
    @Published var recording = false
    @Published var shareRegion = false
    let speaker = AVSpeechSynthesizer()
    private var recorder: AVAudioRecorder?
    private var stopping = false

    func send(spoken: Bool = false) async {
        let text = draft.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !busy, !recording, !text.isEmpty else { return }
        speaker.stopSpeaking(at: .immediate)
        turns.append(Turn(user: true, text: text))
        draft = ""; busy = true; notice = "Thinking…"
        defer { busy = false }
        do {
            let input = try JSONSerialization.data(withJSONObject: turns.suffix(16).map { ["user": $0.user, "text": $0.text] as [String: Any] })
            let mode = shareRegion ? "screen" : "chat"
            shareRegion = false
            if mode == "screen" { notice = "Select a screen region · Esc cancels" }
            let reply = try await Worker.run("native_bridge", [mode], input: input)
            turns.append(Turn(user: false, text: reply))
            notice = ""
            if spoken && UserDefaults.standard.object(forKey: "spokenReplies") as? Bool != false {
                speaker.speak(AVSpeechUtterance(string: reply))
            }
        } catch {
            turns.removeLast()
            draft = text
            notice = error.localizedDescription
        }
    }

    func mic() async {
        if recording {
            recorder?.stop()
            await finishRecording()
            return
        }
        guard !busy else { return }
        speaker.stopSpeaking(at: .immediate)
        busy = true
        defer { busy = false }
        guard await AVCaptureDevice.requestAccess(for: .audio) else {
            notice = "Enable microphone access for Jarvis in System Settings → Privacy & Security → Microphone."
            return
        }
        let url = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString + ".wav")
        do {
            let capture = try AVAudioRecorder(url: url, settings: [AVFormatIDKey: kAudioFormatLinearPCM, AVSampleRateKey: 16000, AVNumberOfChannelsKey: 1, AVLinearPCMBitDepthKey: 16, AVLinearPCMIsFloatKey: false, AVLinearPCMIsBigEndianKey: false])
            capture.delegate = self
            guard capture.record(forDuration: 120) else { throw Worker.failure("Could not open the selected microphone.") }
            recorder = capture; recording = true; notice = "Listening · click Stop to send"
        } catch {
            try? FileManager.default.removeItem(at: url)
            notice = error.localizedDescription
        }
    }

    nonisolated func audioRecorderDidFinishRecording(_ recorder: AVAudioRecorder, successfully flag: Bool) {
        Task { @MainActor in
            guard self.recorder === recorder else { return }
            if flag { await self.finishRecording() }
            else { self.cancelCapture(); self.notice = "Recording interrupted. Try again." }
        }
    }

    func cancelCapture() {
        let capture = recorder
        recorder = nil
        capture?.stop()
        if let url = capture?.url { try? FileManager.default.removeItem(at: url) }
        recording = false; notice = ""
    }

    func finishRecording() async {
        guard let capture = recorder, !stopping else { return }
        stopping = true; recorder = nil; recording = false; busy = true; notice = "Transcribing on your Mac…"
        defer { stopping = false }
        do {
            let audio = try Data(contentsOf: capture.url)
            try? FileManager.default.removeItem(at: capture.url)
            draft = try await Worker.run("vocal", input: audio)
            busy = false
            await send(spoken: true)
        } catch {
            try? FileManager.default.removeItem(at: capture.url)
            busy = false; notice = error.localizedDescription
        }
    }

    func loadLibrary() async {
        library = "Loading…"
        do { library = try await Worker.run("native_bridge", ["library"])
            if library.isEmpty { library = "No saved items in the current project." }
        } catch { library = error.localizedDescription }
    }

    func advanced() async {
        busy = true; notice = "Opening advanced controls…"
        defer { busy = false }
        do {
            _ = try await Worker.run("start_centre")
            guard NSWorkspace.shared.open(URL(string: "http://127.0.0.1:8766/centre")!) else { throw Worker.failure("Could not open the dashboard.") }
            notice = ""
        } catch { notice = error.localizedDescription }
    }
}

struct Home: View {
    @StateObject var chat = Conversation()
    @State var sidebar = false
    @AppStorage("spokenReplies") var spokenReplies = true
    let accent = Color(red: 0.34, green: 0.84, blue: 0.75)

    var body: some View {
        HStack(spacing: 0) {
            if sidebar {
                VStack(alignment: .leading, spacing: 10) {
                    Text("JARVIS").font(.caption.bold()).tracking(3).padding(.bottom, 16)
                    ForEach(Pane.allCases, id: \.self) { pane in
                        Button { chat.pane = pane; chat.notice = "" } label: {
                            Label(pane.rawValue, systemImage: pane.icon).frame(maxWidth: .infinity, alignment: .leading).padding(8)
                                .background(chat.pane == pane ? accent.opacity(0.16) : .clear, in: RoundedRectangle(cornerRadius: 8))
                        }.buttonStyle(.plain).disabled(chat.busy || chat.recording)
                    }
                    Button {
                        chat.pane = .chat
                        chat.shareRegion.toggle()
                        sidebar = false
                    } label: {
                        Label("LumaDeck", systemImage: "viewfinder")
                    }.buttonStyle(.plain).padding(8).disabled(chat.busy || chat.recording)
                    Spacer()
                }.padding(16).frame(width: 180).background(.ultraThinMaterial)
            }
            VStack(spacing: 18) {
                HStack {
                    Button { sidebar.toggle() } label: { Image(systemName: "sidebar.left") }.help("Toggle sidebar").accessibilityLabel("Toggle sidebar")
                    Spacer()
                    Text(chat.pane.rawValue).font(.headline)
                    Spacer()
                    if chat.pane == .chat && !chat.turns.isEmpty {
                        Button { chat.shareRegion = false; chat.turns = []; chat.draft = ""; chat.notice = ""; chat.speaker.stopSpeaking(at: .immediate) } label: { Image(systemName: "square.and.pencil") }.disabled(chat.busy || chat.recording).help("New conversation")
                    }
                }.buttonStyle(.borderless)
                switch chat.pane {
                case .chat:
                    if chat.turns.isEmpty {
                        Spacer()
                        Image(systemName: "waveform").font(.system(size: 45, weight: .medium)).foregroundStyle(accent)
                            .frame(width: 96, height: 96).background(accent.opacity(0.1), in: Circle())
                        Text("Talk to Jarvis").font(.system(size: 36, weight: .semibold, design: .rounded))
                        Spacer()
                    } else {
                        ScrollViewReader { proxy in ScrollView {
                            VStack(alignment: .leading, spacing: 18) {
                                ForEach(chat.turns) { turn in
                                    VStack(alignment: .leading, spacing: 5) {
                                        Text(turn.user ? "You" : "Jarvis").font(.caption.bold()).foregroundStyle(turn.user ? Color.secondary : accent)
                                        Text(turn.text).textSelection(.enabled)
                                    }.id(turn.id).frame(maxWidth: .infinity, alignment: .leading)
                                }
                            }.padding(.vertical)
                        }.onChange(of: chat.turns.count) { _ in if let id = chat.turns.last?.id { proxy.scrollTo(id, anchor: .bottom) } } }
                    }
                    if chat.shareRegion {
                        HStack {
                            Text("LumaDeck · Your next question and selected screen region go to Gemini.").font(.callout)
                            Button("Remove") { chat.shareRegion = false }.disabled(chat.recording)
                        }
                    }
                    HStack {
                        TextField("Message Jarvis", text: $chat.draft).textFieldStyle(.plain)
                            .onSubmit { Task { await chat.send() } }.disabled(chat.busy || chat.recording)
                        Button { Task { await chat.send() } } label: { Image(systemName: "arrow.up.circle.fill").font(.title2) }
                            .buttonStyle(.plain).accessibilityLabel("Send message").disabled(chat.draft.isEmpty || chat.busy || chat.recording)
                    }.padding(14).background(.regularMaterial, in: RoundedRectangle(cornerRadius: 16))
                    HStack {
                        Button { Task { await chat.mic() } } label: {
                            Label(chat.recording ? "Stop and send" : "Talk", systemImage: chat.recording ? "stop.fill" : "mic.fill")
                        }.keyboardShortcut("m", modifiers: [.command, .shift]).disabled(chat.busy || (!chat.recording && !chat.draft.isEmpty))
                        if chat.recording { Button("Cancel") { chat.cancelCapture() } }
                        if !chat.turns.isEmpty { Button("Mute playback") { chat.speaker.stopSpeaking(at: .immediate) } }
                    }
                case .library:
                    ScrollView { Text(chat.library).textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading) }.task { await chat.loadLibrary() }
                case .settings:
                    Toggle("Speak replies after voice messages", isOn: $spokenReplies)
                    Text("Recordings are transcribed on this Mac. The transcript goes to your configured Jarvis provider when you stop and send.").foregroundStyle(.secondary)
                    Button("Open skills and advanced controls…") { Task { await chat.advanced() } }.disabled(chat.busy)
                    Spacer()
                }
                if !chat.notice.isEmpty { Text(chat.notice).font(.callout).foregroundStyle(.secondary).textSelection(.enabled) }
            }.padding(24).frame(maxWidth: .infinity, maxHeight: .infinity)
        }.background(Color(red: 0.055, green: 0.075, blue: 0.085)).foregroundStyle(.primary)
            .preferredColorScheme(.dark).tint(accent).frame(minWidth: 550, minHeight: 410)
            .onDisappear { chat.cancelCapture(); chat.speaker.stopSpeaking(at: .immediate) }
    }
}

@main struct JarvisApp: App {
    var body: some Scene {
        Window("Jarvis", id: "conversation") { Home() }.defaultSize(width: 740, height: 540)
    }
}

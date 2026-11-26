import SwiftUI

/// Lightweight host app required by iOS to bundle the Share Extension.
/// Also lets you paste any X link to test the video age analyzer directly.
struct ContentView: View {
    @State private var urlText = ""
    @State private var isLoading = false
    @State private var result: VideoAgeResult?
    @State private var errorMessage: String?

    private let analyzer = VideoAgeAnalyzer()

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 20) {
                    setupCard
                    testerSection

                    if let result {
                        VideoAgeCardView(result: result)
                    } else if let errorMessage {
                        Label(errorMessage, systemImage: "exclamationmark.triangle")
                            .font(.subheadline)
                            .foregroundStyle(.orange)
                    }
                }
                .padding()
            }
            .navigationTitle("X Video Age")
        }
    }

    private var setupCard: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("Use inside the X app")
                .font(.headline)

            stepRow(number: "1", text: "Tap Share on any video post in X.")
            stepRow(number: "2", text: "Tap \"Video Age\" in the Share Sheet.")
            stepRow(number: "3", text: "Tip: Tap \"Edit Actions\" in the Share Sheet to pin Video Age to the top.")
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: 16))
    }

    private func stepRow(number: String, text: String) -> some View {
        HStack(alignment: .top, spacing: 10) {
            Text(number)
                .font(.caption.weight(.bold))
                .frame(width: 22, height: 22)
                .background(Color.accentColor.opacity(0.15), in: Circle())
                .foregroundStyle(Color.accentColor)
            Text(text)
                .font(.subheadline)
                .foregroundStyle(.secondary)
        }
    }

    private var testerSection: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("Quick Test")
                .font(.headline)

            HStack(spacing: 8) {
                TextField("Paste an x.com post link…", text: $urlText)
                    .textFieldStyle(.roundedBorder)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                    .keyboardType(.URL)

                Button {
                    Task { await checkLink() }
                } label: {
                    if isLoading {
                        ProgressView()
                    } else {
                        Text("Check")
                            .fontWeight(.semibold)
                    }
                }
                .buttonStyle(.borderedProminent)
                .disabled(urlText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || isLoading)
            }
        }
    }

    private func checkLink() async {
        isLoading = true
        errorMessage = nil
        defer { isLoading = false }

        do {
            result = try await analyzer.analyze(input: urlText)
        } catch {
            result = nil
            errorMessage = error.localizedDescription
        }
    }
}

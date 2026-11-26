import SwiftUI
import UIKit
import UniformTypeIdentifiers

/// Minimal Share Extension entry point that floats a compact video-age overlay over X.
@objc(ShareViewController)
final class ShareViewController: UIViewController {
    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .clear

        let overlay = ShareOverlayView(
            loadInput: { [weak self] in
                await self?.extractSharedText()
            },
            onDismiss: { [weak self] in
                self?.extensionContext?.completeRequest(returningItems: nil, completionHandler: nil)
            }
        )

        let host = UIHostingController(rootView: overlay)
        host.view.backgroundColor = .clear
        host.view.translatesAutoresizingMaskIntoConstraints = false

        addChild(host)
        view.addSubview(host.view)
        NSLayoutConstraint.activate([
            host.view.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            host.view.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            host.view.topAnchor.constraint(equalTo: view.topAnchor),
            host.view.bottomAnchor.constraint(equalTo: view.bottomAnchor)
        ])
        host.didMove(toParent: self)
    }

    private func extractSharedText() async -> String? {
        guard let items = extensionContext?.inputItems as? [NSExtensionItem] else {
            return nil
        }

        for item in items {
            guard let providers = item.attachments else { continue }
            for provider in providers {
                if provider.hasItemConformingToTypeIdentifier(UTType.url.identifier),
                   let url = await loadItem(from: provider, typeIdentifier: UTType.url.identifier) as? URL {
                    return url.absoluteString
                }
                if provider.hasItemConformingToTypeIdentifier(UTType.plainText.identifier),
                   let text = await loadItem(from: provider, typeIdentifier: UTType.plainText.identifier) as? String {
                    return text
                }
            }
        }
        return nil
    }

    private func loadItem(from provider: NSItemProvider, typeIdentifier: String) async -> NSSecureCoding? {
        await withCheckedContinuation { continuation in
            provider.loadItem(forTypeIdentifier: typeIdentifier, options: nil) { item, _ in
                continuation.resume(returning: item)
            }
        }
    }
}

private struct ShareOverlayView: View {
    enum State {
        case loading
        case loaded(VideoAgeResult)
        case failed(String)
    }

    let loadInput: () async -> String?
    let onDismiss: () -> Void

    @State private var state: State = .loading
    private let analyzer = VideoAgeAnalyzer()

    var body: some View {
        ZStack(alignment: .bottom) {
            Color.black.opacity(0.35)
                .ignoresSafeArea()
                .onTapGesture(perform: onDismiss)

            contentCard
                .padding(.horizontal, 16)
                .padding(.bottom, 24)
                .transition(.move(edge: .bottom).combined(with: .opacity))
        }
        .animation(.spring(response: 0.3, dampingFraction: 0.85), value: stateKey)
        .task {
            await runAnalysis()
        }
    }

    private var stateKey: String {
        switch state {
        case .loading: return "loading"
        case .loaded:  return "loaded"
        case .failed:  return "failed"
        }
    }

    @ViewBuilder
    private var contentCard: some View {
        switch state {
        case .loading:
            HStack(spacing: 12) {
                ProgressView()
                Text("Checking video age…")
                    .font(.subheadline.weight(.medium))
                Spacer()
                Button("Cancel", action: onDismiss)
                    .font(.subheadline)
            }
            .padding(18)
            .background(Color(.systemBackground))
            .clipShape(RoundedRectangle(cornerRadius: 20, style: .continuous))
            .shadow(color: .black.opacity(0.16), radius: 20, y: 8)

        case .loaded(let result):
            VideoAgeCardView(result: result, onDismiss: onDismiss)

        case .failed(let message):
            VStack(alignment: .leading, spacing: 12) {
                HStack {
                    Label("Couldn't Check Age", systemImage: "exclamationmark.triangle.fill")
                        .font(.headline)
                        .foregroundStyle(.orange)
                    Spacer()
                    Button(action: onDismiss) {
                        Image(systemName: "xmark.circle.fill")
                            .font(.title3)
                            .foregroundStyle(.secondary)
                    }
                    .buttonStyle(.plain)
                }
                Text(message)
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            }
            .padding(18)
            .background(Color(.systemBackground))
            .clipShape(RoundedRectangle(cornerRadius: 20, style: .continuous))
            .shadow(color: .black.opacity(0.16), radius: 20, y: 8)
        }
    }

    private func runAnalysis() async {
        guard let sharedText = await loadInput(), !sharedText.isEmpty else {
            state = .failed("No X post link was received from the Share Sheet.")
            return
        }
        do {
            let result = try await analyzer.analyze(input: sharedText)
            state = .loaded(result)
        } catch {
            state = .failed(error.localizedDescription)
        }
    }
}

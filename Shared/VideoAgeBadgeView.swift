import SwiftUI

/// Compact, color-coded overlay card displaying how old an embedded X video is.
struct VideoAgeCardView: View {
    let result: VideoAgeResult
    var onDismiss: (() -> Void)? = nil

    private var tier: AgeTier { result.ageTier() }

    private var accentColor: Color {
        switch tier {
        case .fresh:  return Color(red: 0.13, green: 0.77, blue: 0.37) // Green
        case .recent: return Color(red: 0.22, green: 0.62, blue: 0.96) // Sky blue
        case .aging:  return Color(red: 0.96, green: 0.62, blue: 0.05) // Amber
        case .old:    return Color(red: 0.94, green: 0.27, blue: 0.27) // Coral red
        }
    }

    private var iconName: String {
        switch tier {
        case .fresh:  return "sparkles"
        case .recent: return "clock"
        case .aging:  return "clock.badge.exclamationmark"
        case .old:    return "hourglass.bottomhalf.filled"
        }
    }

    private static let dateFormatter: DateFormatter = {
        let f = DateFormatter()
        f.dateStyle = .medium
        f.timeStyle = .none
        return f
    }()

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            // Top bar: color-coded age pill + close button
            HStack(alignment: .center, spacing: 10) {
                HStack(spacing: 6) {
                    Image(systemName: iconName)
                        .font(.subheadline.weight(.semibold))
                    Text("\(result.shortAgeString()) old")
                        .font(.headline.weight(.bold))
                }
                .foregroundStyle(.white)
                .padding(.horizontal, 12)
                .padding(.vertical, 6)
                .background(accentColor.gradient, in: Capsule())

                Text(tier.label)
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(accentColor)

                Spacer()

                if let onDismiss {
                    Button(action: onDismiss) {
                        Image(systemName: "xmark.circle.fill")
                            .font(.title3)
                            .foregroundStyle(.secondary)
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel("Dismiss")
                }
            }

            // Recycled video callout (shown when video is older than the post sharing it)
            if let gap = result.recycledGapString() {
                HStack(spacing: 8) {
                    Image(systemName: "arrow.triangle.2.circlepath")
                        .font(.subheadline.weight(.semibold))
                    Text("Recycled video — \(gap) older than this post")
                        .font(.subheadline.weight(.medium))
                }
                .foregroundStyle(accentColor)
                .padding(.horizontal, 10)
                .padding(.vertical, 8)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(accentColor.opacity(0.12), in: RoundedRectangle(cornerRadius: 10))
            }

            // Compact timeline details
            VStack(spacing: 8) {
                detailRow(
                    label: result.hasVideo ? result.source.rawValue : "Post date",
                    value: Self.dateFormatter.string(from: result.videoDate)
                )

                if result.isRecycled {
                    detailRow(
                        label: "Shared in post",
                        value: Self.dateFormatter.string(from: result.postDate)
                    )
                }

                if let handle = result.authorHandle {
                    detailRow(label: "Account", value: handle)
                }
            }
            .padding(12)
            .background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: 12))

            if !result.hasVideo {
                Label("No embedded video detected — showing post age instead.", systemImage: "info.circle")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
        }
        .padding(18)
        .background(Color(.systemBackground))
        .clipShape(RoundedRectangle(cornerRadius: 20, style: .continuous))
        .shadow(color: .black.opacity(0.16), radius: 20, y: 8)
    }

    private func detailRow(label: String, value: String) -> some View {
        HStack {
            Text(label)
                .font(.subheadline)
                .foregroundStyle(.secondary)
            Spacer()
            Text(value)
                .font(.subheadline.weight(.semibold))
                .foregroundStyle(.primary)
        }
    }
}

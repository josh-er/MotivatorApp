import SwiftUI

/// Reviewer demo mode (SPEC §12): shown in place of the "link sent by text"
/// message when the server returns a demo settings link.
struct DemoSettingsLinkView: View {
    let url: URL

    var body: some View {
        Link(destination: url) {
            Text("Demo mode: tap to open your settings page")
                .font(.footnote.weight(.semibold))
                .foregroundColor(.accentGreenText)
                .multilineTextAlignment(.center)
                .fixedSize(horizontal: false, vertical: true)
                .frame(maxWidth: .infinity)
                .padding(12)
                .overlay(
                    RoundedRectangle(cornerRadius: 8)
                        .stroke(Color.accentGreenText, lineWidth: 1)
                )
        }
        // Keep it readable on iPad instead of stretching across the screen.
        .frame(maxWidth: 480)
        .accessibilityHint("Opens the settings page in your browser")
    }
}

#Preview {
    DemoSettingsLinkView(url: URL(string: "https://example.com/settings?token=x")!)
        .padding()
}

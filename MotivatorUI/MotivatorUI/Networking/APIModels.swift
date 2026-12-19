import Foundation

struct SubmitRequest: Encodable {
    let phone: String
    let timezone: String
}

struct SubmitResponse: Decodable {
    let status: String
    let timezone: String
}

struct SettingsLinkRequest: Encodable {
    let phone: String
}

/// Body of POST /request-settings-link. `demo_settings_link` is present only
/// for the reviewer demo number (SPEC §12).
struct SettingsLinkResponse: Decodable {
    let demoSettingsLink: String?

    enum CodingKeys: String, CodingKey {
        case demoSettingsLink = "demo_settings_link"
    }
}

struct ErrorResponse: Decodable {
    let error: String
}

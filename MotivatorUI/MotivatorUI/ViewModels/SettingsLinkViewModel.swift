import Foundation
import Combine

class SettingsLinkViewModel: ObservableObject {
    @Published var phone: String
    @Published var message: String = ""
    @Published var isLoading: Bool = false
    @Published var isError: Bool = false
    /// Set only when the server returns a demo settings link (reviewer demo mode).
    @Published var demoSettingsLink: URL? = nil

    var canRequestSettingsLink: Bool { phone.filter(\.isNumber).count == 10 }

    private let client = APIClient()

    init(phone: String = "") {
        self.phone = phone
    }

    func requestSettingsLink() {
        isLoading = true
        message = ""
        isError = false
        demoSettingsLink = nil

        let body = ["phone": phone]

        client.postJSONReturningData(url: APIEndpoints.requestSettingsLink, body: body) { result in
            DispatchQueue.main.async {
                self.isLoading = false

                switch result {
                case .success(let data):
                    self.isError = false
                    if let url = Self.demoLink(from: data) {
                        self.message = ""
                        self.demoSettingsLink = url
                    } else {
                        self.message = "If you're signed up, a settings link will be sent."
                    }

                case .failure(let error):
                    if case APIError.httpStatus(429, _) = error {
                        self.message = "A settings link was recently sent to your phone. Please wait 30 minutes before requesting another."
                    } else {
                        self.message = "Request failed."
                    }
                    self.isError = true
                }
            }
        }
    }

    /// Extracts `demo_settings_link` from the response, accepting it only if it
    /// is an https/http URL on our own backend host.
    private static func demoLink(from data: Data) -> URL? {
        guard let response = try? JSONDecoder().decode(SettingsLinkResponse.self, from: data),
              let string = response.demoSettingsLink,
              let url = URL(string: string),
              let scheme = url.scheme?.lowercased(), scheme == "https" || scheme == "http",
              let host = url.host,
              host == URL(string: APIEndpoints.baseURL)?.host
        else { return nil }
        return url
    }
}

import Foundation

enum APIError: Error {
    case network(Error)
    case httpStatus(Int, String?)
}

class APIClient {

    /// Fire-and-forget POST: reports success/failure only and discards the
    /// response body. Existing callers use this.
    func postJSON(url: String, body: [String: Any], completion: @escaping (Result<Void, Error>) -> Void) {
        postJSONReturningData(url: url, body: body) { result in
            completion(result.map { _ in () })
        }
    }

    /// Same request as `postJSON`, but hands back the (2xx) response body so a
    /// caller can decode it.
    func postJSONReturningData(url: String, body: [String: Any], completion: @escaping (Result<Data, Error>) -> Void) {
        guard let url = URL(string: url) else { return }

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")

        request.httpBody = try? JSONSerialization.data(withJSONObject: body)

        URLSession.shared.dataTask(with: request) { data, response, error in
            if let error = error {
                completion(.failure(APIError.network(error)))
                return
            }

            if let httpResponse = response as? HTTPURLResponse, !(200...299).contains(httpResponse.statusCode) {
                let errorCode = data.flatMap { try? JSONDecoder().decode(ErrorResponse.self, from: $0) }?.error
                completion(.failure(APIError.httpStatus(httpResponse.statusCode, errorCode)))
                return
            }

            completion(.success(data ?? Data()))
        }.resume()
    }
}

import Foundation
import CoreNFC

final class NfcSessionBridge: NSObject, NFCNDEFReaderSessionDelegate {
  private var session: NFCNDEFReaderSession?
  private var mode: Mode = .read
  private var writeUrlString: String?
  private var completion: ((Result<[String: Any], Error>) -> Void)?
  private var didFinish = false

  private enum Mode {
    case read
    case write
  }

  static func isAvailable() -> Bool {
    return NFCNDEFReaderSession.readingAvailable
  }

  func readNdef(prompt: String, completion: @escaping (Result<[String: Any], Error>) -> Void) {
    guard Self.isAvailable() else {
      completion(.failure(NSError(
        domain: "StackersNFC",
        code: 1,
        userInfo: [NSLocalizedDescriptionKey: "NFC scanning is not available on this device."]
      )))
      return
    }
    self.mode = .read
    self.writeUrlString = nil
    self.completion = completion
    self.didFinish = false

    let reader = NFCNDEFReaderSession(delegate: self, queue: nil, invalidateAfterFirstRead: true)
    reader.alertMessage = prompt
    self.session = reader
    reader.begin()
  }

  func writeNdefUrl(urlString: String, prompt: String, completion: @escaping (Result<[String: Any], Error>) -> Void) {
    guard Self.isAvailable() else {
      completion(.failure(NSError(
        domain: "StackersNFC",
        code: 1,
        userInfo: [NSLocalizedDescriptionKey: "NFC writing is not available on this device."]
      )))
      return
    }
    guard URL(string: urlString) != nil else {
      completion(.failure(NSError(
        domain: "StackersNFC",
        code: 2,
        userInfo: [NSLocalizedDescriptionKey: "Invalid URL payload for NFC tag."]
      )))
      return
    }
    self.mode = .write
    self.writeUrlString = urlString
    self.completion = completion
    self.didFinish = false

    let reader = NFCNDEFReaderSession(delegate: self, queue: nil, invalidateAfterFirstRead: false)
    reader.alertMessage = prompt
    self.session = reader
    reader.begin()
  }

  private func finish(_ result: Result<[String: Any], Error>) {
    guard !didFinish else { return }
    didFinish = true
    let cb = completion
    completion = nil
    session = nil
    cb?(result)
  }

  func readerSession(_ session: NFCNDEFReaderSession, didInvalidateWithError error: Error) {
    finish(.failure(error))
  }

  func readerSession(_ session: NFCNDEFReaderSession, didDetectNDEFs messages: [NFCNDEFMessage]) {
    guard mode == .read else { return }
    var records: [[String: Any]] = []
    var firstUrl: String?
    var firstText: String?

    for msg in messages {
      for rec in msg.records {
        if let uri = rec.wellKnownTypeURIPayload()?.absoluteString {
          if firstUrl == nil { firstUrl = uri }
          records.append(["kind": "uri", "value": uri])
        } else {
          let (text, locale) = rec.wellKnownTypeTextPayload()
          if let text {
            if firstText == nil { firstText = text }
            records.append(["kind": "text", "value": text, "locale": locale?.identifier ?? ""])
          } else if let fallback = String(data: rec.payload, encoding: .utf8), !fallback.isEmpty {
            records.append(["kind": "raw", "value": fallback])
          }
        }
      }
    }

    finish(.success([
      "url": firstUrl ?? NSNull(),
      "text": firstText ?? NSNull(),
      "records": records,
    ]))
  }

  func readerSession(_ session: NFCNDEFReaderSession, didDetect tags: [NFCNDEFTag]) {
    guard mode == .write, let tag = tags.first, let urlString = writeUrlString, let url = URL(string: urlString) else {
      return
    }
    session.connect(to: tag) { error in
      if let error {
        session.invalidate(errorMessage: error.localizedDescription)
        self.finish(.failure(error))
        return
      }
      tag.queryNDEFStatus { status, _, queryError in
        if let queryError {
          session.invalidate(errorMessage: queryError.localizedDescription)
          self.finish(.failure(queryError))
          return
        }
        guard status == .readWrite else {
          let err = NSError(
            domain: "StackersNFC",
            code: 3,
            userInfo: [NSLocalizedDescriptionKey: "NFC tag is read-only or not NDEF-formatted."]
          )
          session.invalidate(errorMessage: err.localizedDescription)
          self.finish(.failure(err))
          return
        }
        guard let payload = NFCNDEFPayload.wellKnownTypeURIPayload(url: url) else {
          let err = NSError(
            domain: "StackersNFC",
            code: 4,
            userInfo: [NSLocalizedDescriptionKey: "Could not encode URI NDEF record."]
          )
          session.invalidate(errorMessage: err.localizedDescription)
          self.finish(.failure(err))
          return
        }
        let message = NFCNDEFMessage(records: [payload])
        tag.writeNDEF(message) { writeError in
          if let writeError {
            session.invalidate(errorMessage: writeError.localizedDescription)
            self.finish(.failure(writeError))
            return
          }
          session.alertMessage = "NFC tag written successfully."
          session.invalidate()
          self.finish(.success(["ok": true, "url": urlString]))
        }
      }
    }
  }
}

import Foundation
import CryptoKit

enum CryptoBridge {
  static let prefix = "aesgcm:v1:"

  private static func keyFromHex(_ hex: String) throws -> SymmetricKey {
    let cleaned = hex.trimmingCharacters(in: .whitespacesAndNewlines)
    var bytes: [UInt8] = []
    bytes.reserveCapacity(cleaned.count / 2)
    var idx = cleaned.startIndex
    while idx < cleaned.endIndex {
      let next = cleaned.index(idx, offsetBy: 2, limitedBy: cleaned.endIndex) ?? cleaned.endIndex
      guard next <= cleaned.endIndex, cleaned.distance(from: idx, to: next) == 2,
            let byte = UInt8(cleaned[idx..<next], radix: 16) else {
        throw NSError(domain: "StackersCrypto", code: 1, userInfo: [NSLocalizedDescriptionKey: "Invalid hex key."])
      }
      bytes.append(byte)
      idx = next
    }
    if bytes.count < 32 {
      let hashed = SHA256.hash(data: Data(bytes))
      return SymmetricKey(data: hashed)
    }
    return SymmetricKey(data: Data(bytes.prefix(32)))
  }

  static func encrypt(plainText: String, hexKey: String) throws -> String {
    let key = try keyFromHex(hexKey)
    let data = Data(plainText.utf8)
    let sealed = try AES.GCM.seal(data, using: key)
    guard let combined = sealed.combined else {
      throw NSError(domain: "StackersCrypto", code: 2, userInfo: [NSLocalizedDescriptionKey: "AES-GCM combine failed."])
    }
    return prefix + combined.base64EncodedString()
  }

  static func decrypt(payload: String, hexKey: String) throws -> String {
    let key = try keyFromHex(hexKey)
    guard payload.hasPrefix(prefix) else {
      throw NSError(domain: "StackersCrypto", code: 3, userInfo: [NSLocalizedDescriptionKey: "Unsupported ciphertext prefix."])
    }
    let b64 = String(payload.dropFirst(prefix.count))
    guard let combined = Data(base64Encoded: b64) else {
      throw NSError(domain: "StackersCrypto", code: 4, userInfo: [NSLocalizedDescriptionKey: "Invalid Base64 ciphertext."])
    }
    let box = try AES.GCM.SealedBox(combined: combined)
    let opened = try AES.GCM.open(box, using: key)
    guard let str = String(data: opened, encoding: .utf8) else {
      throw NSError(domain: "StackersCrypto", code: 5, userInfo: [NSLocalizedDescriptionKey: "Decrypted payload is not valid UTF-8."])
    }
    return str
  }
}

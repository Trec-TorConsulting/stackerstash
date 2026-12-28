import Foundation
import Vision
import CoreImage
import UIKit

final class VisionProcessor {
  private static func loadCGImage(from uriString: String) throws -> CGImage {
    let url: URL
    if uriString.hasPrefix("file://"), let parsed = URL(string: uriString) {
      url = parsed
    } else {
      url = URL(fileURLWithPath: uriString)
    }
    guard let image = UIImage(contentsOfFile: url.path) else {
      throw NSError(
        domain: "StackersVision",
        code: 1,
        userInfo: [NSLocalizedDescriptionKey: "Could not load image at \(uriString)"]
      )
    }
    if let cg = image.cgImage, image.imageOrientation == .up {
      return cg
    }
    let renderer = UIGraphicsImageRenderer(size: image.size)
    let normalized = renderer.image { _ in
      image.draw(in: CGRect(origin: .zero, size: image.size))
    }
    guard let cg = normalized.cgImage else {
      throw NSError(
        domain: "StackersVision",
        code: 2,
        userInfo: [NSLocalizedDescriptionKey: "Failed to normalize image orientation."]
      )
    }
    return cg
  }

  static func recognizeText(uri: String) throws -> [[String: Any]] {
    let cgImage = try loadCGImage(from: uri)
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = false

    let handler = VNImageRequestHandler(cgImage: cgImage, options: [:])
    try handler.perform([request])

    guard let observations = request.results else { return [] }
    return observations.compactMap { obs in
      guard let top = obs.topCandidates(1).first else { return nil }
      let box = obs.boundingBox
      return [
        "text": top.string,
        "confidence": Double(top.confidence),
        "box": [
          "x": Double(box.origin.x),
          "y": Double(1.0 - box.origin.y - box.size.height),
          "width": Double(box.size.width),
          "height": Double(box.size.height),
        ],
      ]
    }
  }

  static func detectBarcodes(uri: String) throws -> [[String: Any]] {
    let cgImage = try loadCGImage(from: uri)
    let request = VNDetectBarcodesRequest()
    let handler = VNImageRequestHandler(cgImage: cgImage, options: [:])
    try handler.perform([request])

    guard let observations = request.results else { return [] }
    return observations.compactMap { obs in
      guard let value = obs.payloadStringValue else { return nil }
      let box = obs.boundingBox
      return [
        "value": value,
        "symbology": obs.symbology.rawValue,
        "box": [
          "x": Double(box.origin.x),
          "y": Double(1.0 - box.origin.y - box.size.height),
          "width": Double(box.size.width),
          "height": Double(box.size.height),
        ],
      ]
    }
  }

  static func detectRectangle(uri: String) throws -> [String: Any]? {
    let cgImage = try loadCGImage(from: uri)
    let request = VNDetectRectanglesRequest()
    request.maximumObservations = 1
    request.minimumConfidence = 0.6
    request.minimumAspectRatio = 0.3
    request.maximumAspectRatio = 1.0

    let handler = VNImageRequestHandler(cgImage: cgImage, options: [:])
    try handler.perform([request])

    guard let obs = request.results?.first else { return nil }
    func pt(_ p: CGPoint) -> [String: Double] {
      return ["x": Double(p.x), "y": Double(1.0 - p.y)]
    }
    return [
      "confidence": Double(obs.confidence),
      "topLeft": pt(obs.topLeft),
      "topRight": pt(obs.topRight),
      "bottomLeft": pt(obs.bottomLeft),
      "bottomRight": pt(obs.bottomRight),
    ]
  }

  static func liftSubjectMask(uri: String) throws -> String {
    guard #available(iOS 17.0, *) else {
      throw NSError(
        domain: "StackersVision",
        code: 3,
        userInfo: [NSLocalizedDescriptionKey: "Foreground subject lifting requires iOS 17 or newer."]
      )
    }

    let cgImage = try loadCGImage(from: uri)
    let inputCI = CIImage(cgImage: cgImage)
    let request = VNGenerateForegroundInstanceMaskRequest()
    let handler = VNImageRequestHandler(ciImage: inputCI, options: [:])
    try handler.perform([request])

    guard let result = request.results?.first, !result.allInstances.isEmpty else {
      throw NSError(
        domain: "StackersVision",
        code: 4,
        userInfo: [NSLocalizedDescriptionKey: "No foreground subject detected to isolate."]
      )
    }

    let maskBuffer = try result.generateScaledMaskForImage(forInstances: result.allInstances, from: handler)
    let maskCI = CIImage(cvPixelBuffer: maskBuffer)
    let background = CIImage(color: .clear).cropped(to: inputCI.extent)

    guard let blend = CIFilter(name: "CIBlendWithMask") else {
      throw NSError(
        domain: "StackersVision",
        code: 5,
        userInfo: [NSLocalizedDescriptionKey: "CIBlendWithMask filter unavailable."]
      )
    }
    blend.setValue(inputCI, forKey: kCIInputImageKey)
    blend.setValue(background, forKey: kCIInputBackgroundImageKey)
    blend.setValue(maskCI, forKey: kCIInputMaskImageKey)

    guard let outputCI = blend.outputImage else {
      throw NSError(
        domain: "StackersVision",
        code: 6,
        userInfo: [NSLocalizedDescriptionKey: "Failed to composite lifted subject."]
      )
    }

    let context = CIContext(options: nil)
    guard let outCG = context.createCGImage(outputCI, from: inputCI.extent) else {
      throw NSError(
        domain: "StackersVision",
        code: 7,
        userInfo: [NSLocalizedDescriptionKey: "Failed to render lifted subject image."]
      )
    }

    let outImage = UIImage(cgImage: outCG)
    guard let pngData = outImage.pngData() else {
      throw NSError(
        domain: "StackersVision",
        code: 8,
        userInfo: [NSLocalizedDescriptionKey: "Failed to encode lifted subject PNG."]
      )
    }

    let filename = "stackerstash_cutout_\(UUID().uuidString).png"
    let outUrl = FileManager.default.temporaryDirectory.appendingPathComponent(filename)
    try pngData.write(to: outUrl, options: [.atomic])
    return outUrl.absoluteString
  }
}

// Copyright (c) 2026 [OWNER NAME]. All rights reserved.
import Foundation
import Vision
import ImageIO

// Read only the frame explicitly submitted to this process.
let data = FileHandle.standardInput.readDataToEndOfFile()
guard let source = CGImageSourceCreateWithData(data as CFData, nil),
      let properties = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
      let width = properties[kCGImagePropertyPixelWidth] as? Int,
      let height = properties[kCGImagePropertyPixelHeight] as? Int,
      (1...1800).contains(width), (1...1800).contains(height),
      let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else { exit(2) }

let text = VNRecognizeTextRequest()
text.recognitionLevel = .accurate
let objects = VNClassifyImageRequest()
let handler = VNImageRequestHandler(cgImage: image)
do {
    try handler.perform([text, objects])
    print("On-device image observations (Apple Vision)")
    print("Image dimensions: \(width) × \(height)")
    let words = (text.results ?? []).compactMap { $0.topCandidates(1).first?.string }
    print("Recognized text: " + (words.isEmpty ? "none" : words.joined(separator: "\n")))
    let labels = (objects.results ?? []).filter { $0.confidence >= 0.5 }.prefix(5).map { $0.identifier }
    print("Possible labels: " + (labels.isEmpty ? "none above threshold" : labels.joined(separator: ", ")))
} catch {
    exit(3)
}

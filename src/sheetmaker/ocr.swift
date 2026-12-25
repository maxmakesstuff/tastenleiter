// Reads the text on pictures of pages with Apple's Vision: one line of JSON per picture,
// [{"text", "sure", "x", "y", "w", "h"}] in pixels from the top left. Read whole, a page of music hides
// its small print, so every page is also read in overlapping strips.
import AppKit
import Vision

func larger(_ picture: CGImage, by times: Int) -> CGImage {
    guard let canvas = CGContext(data: nil, width: picture.width * times, height: picture.height * times, bitsPerComponent: 8, bytesPerRow: 0,
                                 space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue) else { return picture }
    canvas.interpolationQuality = .high
    canvas.draw(picture, in: CGRect(x: 0, y: 0, width: canvas.width, height: canvas.height))
    return canvas.makeImage() ?? picture
}

func read(_ picture: CGImage, left: Int = 0, top: Int, close: Bool = false) -> [[String: Any]] {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = true
    request.recognitionLanguages = ["en-US"]
    try? VNImageRequestHandler(cgImage: close ? larger(picture, by: 2) : picture).perform([request])  // places come as shares, so an enlarged picture changes nothing
    let wide = Double(picture.width), high = Double(picture.height)
    return (request.results ?? []).compactMap { line in
        guard let best = line.topCandidates(1).first else { return nil }
        let box = line.boundingBox
        // every piece between two spaces with its own place: a syllable, a hyphen
        let parts: [[String: Any]] = best.string.split(separator: " ").compactMap { piece in
            guard let spot = try? best.boundingBox(for: piece.startIndex..<piece.endIndex)?.boundingBox else { return nil }
            return ["text": String(piece), "x": spot.minX * wide + Double(left), "w": spot.width * wide]
        }
        return ["parts": parts, "text": best.string, "sure": Double(best.confidence), "x": box.minX * wide + Double(left),
                "y": (1 - box.maxY) * high + Double(top), "w": box.width * wide, "h": box.height * high]
    }
}

for path in CommandLine.arguments.dropFirst() where path != "--close" {
    var found: [[String: Any]] = []
    if let image = NSImage(contentsOfFile: path), let page = image.cgImage(forProposedRect: nil, context: nil, hints: nil) {
        found += read(page, top: 0)
        let strip = page.height / 12
        for top in stride(from: 0, to: page.height - strip / 2, by: strip / 2) {
            if let part = page.cropping(to: CGRect(x: 0, y: top, width: page.width, height: min(strip, page.height - top))) {
                found += read(part, top: top)
            }
            // and closer, in three overlapping pieces: small syllables like "to" need it
            if CommandLine.arguments.contains("--close") {
                for piece in 0..<3 {
                    let left = piece * page.width * 3 / 10
                    let area = CGRect(x: left, y: top, width: min(page.width * 2 / 5, page.width - left), height: min(strip, page.height - top))
                    if let part = page.cropping(to: area) { found += read(part, left: left, top: top, close: true) }
                }
            }
        }
    }
    print(String(data: try! JSONSerialization.data(withJSONObject: found), encoding: .utf8)!)
}

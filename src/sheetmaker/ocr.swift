// Reads the text on pictures of pages with Apple's Vision: one line of JSON per picture,
// [{"text", "sure", "x", "y", "w", "h"}] in pixels from the top left. Read whole, a page of music hides
// its small print, so every page is also read in overlapping strips.
import AppKit
import Vision

func read(_ picture: CGImage, top: Int) -> [[String: Any]] {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = true
    request.recognitionLanguages = ["en-US"]
    try? VNImageRequestHandler(cgImage: picture).perform([request])
    let wide = Double(picture.width), high = Double(picture.height)
    return (request.results ?? []).compactMap { line in
        guard let best = line.topCandidates(1).first else { return nil }
        let box = line.boundingBox
        return ["text": best.string, "sure": Double(best.confidence), "x": box.minX * wide,
                "y": (1 - box.maxY) * high + Double(top), "w": box.width * wide, "h": box.height * high]
    }
}

for path in CommandLine.arguments.dropFirst() {
    var found: [[String: Any]] = []
    if let image = NSImage(contentsOfFile: path), let page = image.cgImage(forProposedRect: nil, context: nil, hints: nil) {
        found += read(page, top: 0)
        let strip = page.height / 12
        for top in stride(from: 0, to: page.height - strip / 2, by: strip / 2) {
            if let part = page.cropping(to: CGRect(x: 0, y: top, width: page.width, height: min(strip, page.height - top))) {
                found += read(part, top: top)
            }
        }
    }
    print(String(data: try! JSONSerialization.data(withJSONObject: found), encoding: .utf8)!)
}

// How far is the mouth open? Reads camera pictures from standard input (4 bytes length, then a JPEG)
// and answers each with one line: the height of the gap between the lips as a share of the height
// of the face, or -1 without a face. Uses the face landmarks macOS brings along (Vision); no picture
// is stored or sent anywhere.
import Foundation
import Vision

func read(_ count: Int) -> Data? {
    var data = Data()
    while data.count < count {
        let more = FileHandle.standardInput.readData(ofLength: count - data.count)
        if more.isEmpty { return nil }
        data.append(more)
    }
    return data
}

func openness(_ picture: Data) -> Double {
    let request = VNDetectFaceLandmarksRequest()
    try? VNImageRequestHandler(data: picture, options: [:]).perform([request])
    // the nearest face is the one at the piano
    let faces = (request.results ?? []).sorted { $0.boundingBox.height > $1.boundingBox.height }
    guard let face = faces.first, let lips = face.landmarks?.innerLips, lips.pointCount > 3 else { return -1 }
    // measured across the line from one corner of the mouth to the other, so a tilted head changes nothing
    let size = CGSize(width: face.boundingBox.width * 1000, height: face.boundingBox.height * 1000)
    let points = lips.normalizedPoints.map { CGPoint(x: $0.x * size.width, y: $0.y * size.height) }
    guard let left = points.min(by: { $0.x < $1.x }), let right = points.max(by: { $0.x < $1.x }) else { return -1 }
    let dx = right.x - left.x, dy = right.y - left.y, long = max(1, hypot(dx, dy))
    let off = points.map { (($0.y - left.y) * dx - ($0.x - left.x) * dy) / long }
    return Double((off.max()! - off.min()!) / size.height)
}

while let head = read(4) {
    let count = head.reduce(0) { $0 << 8 | Int($1) }
    guard count > 0, count < 4_000_000, let picture = read(count) else { break }
    let value = autoreleasepool { openness(picture) }
    print(String(format: "%.4f", value))
    fflush(stdout)
}

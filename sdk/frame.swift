// Bind sdk/lilipli.h and link liblilipli.a. The caller selects the source
// checksum from its document. The manifest is from assembly.export.
import Foundation
import CryptoKit
import CLilipli

public struct ClothFrame {
    public enum Failure: Error { case incompatible, rejected }
    private struct Manifest: Decodable {
        struct Initial: Decodable { let bytes: Int; let sha256: String; let ticks: Int }
        let initial: Initial
        let solver: String
        let checksum: String
        let ticks: Int
        let unit: String
    }
    private var frame: Data
    public let ticks: Int

    public init(source: String, manifest: Data, input: Data) throws {
        let doc = try JSONDecoder().decode(Manifest.self, from: manifest)
        guard (32...6_000_000).contains(input.count), doc.solver == "native", doc.unit == "mm",
              doc.checksum == source, (1...10_000).contains(doc.ticks),
              doc.initial.bytes == input.count, doc.initial.ticks == min(8,doc.ticks),
              SHA256.hash(data: input).map({String(format:"%02x",$0)}).joined() == doc.initial.sha256
        else { throw Failure.incompatible }
        frame = Data(input)
        ticks = doc.ticks
    }

    // One synchronous call so the thread-local borrow cannot cross a suspension.
    public static func solve(_ input: Data) throws -> Data {
        guard let ptr = lilipli_frame_buffer(input.count) else { throw Failure.incompatible }
        input.copyBytes(to: ptr, count: input.count)
        let size = lilipli_frame_solve()
        guard size > 0, size % 64 == 0 else { throw Failure.rejected }
        return Data(bytes: ptr, count: size)
    }

    // Commit only complete batches. Rows contain xyz, previous xyz in mm,
    // inverse mass and retention. Keep the topology for the next call.
    public mutating func advance(_ count: Int) throws -> Data {
        guard (1...10_000).contains(count) else { throw Failure.incompatible }
        var pending = frame
        var output = Data()
        for start in stride(from: 0, to: count, by: 8) {
            var n = Double(min(8,count-start)).bitPattern.littleEndian
            withUnsafeBytes(of: &n) { pending.replaceSubrange(24..<32, with: $0) }
            output = try Self.solve(pending)
            pending.replaceSubrange(32..<(32+output.count), with: output)
        }
        frame = pending
        return output
    }
}

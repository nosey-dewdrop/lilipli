// Local Swift smoke client. Copy the borrowed buffer before any further calls.
import Foundation

enum FrameError: Error { case invalidInput, rejected }
func step(_ input: Data) throws -> Data {
    guard let ptr = lilipli_frame_buffer(input.count) else { throw FrameError.invalidInput }
    input.copyBytes(to: ptr, count: input.count)
    let size = lilipli_frame_solve()
    guard size > 0, size % 64 == 0 else { throw FrameError.rejected }
    return Data(bytes: ptr, count: size)
}

let bytes = FileHandle.standardInput.readDataToEndOfFile()
do {
    let output = try step(bytes)
    FileHandle.standardOutput.write(output)
} catch {
    FileHandle.standardError.write(Data("Invalid physics frame\n".utf8))
    exit(2)
}

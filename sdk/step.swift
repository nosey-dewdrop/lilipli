import Foundation
import LilipliCloth

@main
struct Step {
    static func main() {
        do {
            let input = FileHandle.standardInput.readDataToEndOfFile()
            let args = CommandLine.arguments
            let output: Data
            if args.count == 3 {
                let info = try Data(contentsOf: URL(fileURLWithPath: args[1]))
                var frame = try ClothFrame(source: args[2], manifest: info, input: input)
                output = try frame.advance(frame.ticks)
            } else if args.count == 1 {
                output = try ClothFrame.solve(input)
            } else {
                throw ClothFrame.Failure.incompatible
            }
            FileHandle.standardOutput.write(output)
        } catch {
            FileHandle.standardError.write(Data("invalid physics frame\n".utf8))
            exit(2)
        }
    }
}

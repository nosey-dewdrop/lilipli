import Foundation

struct Snapshot: Decodable {
    let cm: Int
    struct Spec: Decodable { let body_cm: Int; let fabric: String }
    struct Cloth: Decodable { let vertices: [[Double]] }
    let spec: Spec
    let cloth: Cloth
}

func solve(_ length: UInt32) throws -> Snapshot {
    guard let ptr = lilipli_skirt_json(length, 80, 1) else { fatalError("solve") }
    let data = Data(bytes: ptr, count: lilipli_json_len())
    let doc = try JSONDecoder().decode(Snapshot.self, from: data)
    precondition(doc.cm == length && doc.spec.body_cm == 80 && doc.spec.fabric == "firm")
    return doc
}
let first = try solve(55)
precondition(lilipli_skirt_json(39, 80, 1) == nil && lilipli_json_len() == 0)
let second = try solve(63)
precondition(first.cloth.vertices.count < second.cloth.vertices.count)
print("Swift", first.cloth.vertices.count, second.cloth.vertices.count)

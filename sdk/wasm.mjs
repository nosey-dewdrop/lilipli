// Accept bytes from fetch(), a local file or an embedded binary.
export async function createEngine(bytes) {
  const { instance } = await WebAssembly.instantiate(bytes)
  const { memory, lilipli_draft_json, lilipli_json_len } = instance.exports
  const decoder = new TextDecoder()
  return (cm, waist = 0, fabric = 'soft', flare = 82) => {
    if (
      ![cm, waist].every((n) => Number.isInteger(n) && n >= 0 && n <= 90) ||
      ![60, 82, 104].includes(flare) ||
      !['soft', 'firm'].includes(fabric)
    )
      throw new RangeError('Invalid input')
    const ptr = lilipli_draft_json(cm, waist, Number(fabric === 'firm'), flare)
    if (!ptr) throw new RangeError('Invalid measurements')
    return JSON.parse(decoder.decode(new Uint8Array(memory.buffer, ptr, lilipli_json_len())))
  }
}

// Input is the portable step.bin produced by assembly.py. Never alias the
// caller's memory. A Wasm solve may resize linear memory and detach old views.
export async function createStepper(bytes) {
  const { instance } = await WebAssembly.instantiate(bytes)
  const { memory, lilipli_frame_buffer: reserve, lilipli_frame_solve: solve } = instance.exports
  if (!reserve || !solve) throw new Error('Eksik fizik motoru')
  return (input, nodes) => {
    const data = input instanceof Uint8Array ? input : new Uint8Array(input)
    if (data.length < 32 || data.length > 6000000) throw new RangeError('Kare boyutu geçersiz')
    const n = new DataView(data.buffer, data.byteOffset, data.byteLength).getFloat64(0, true)
    if (!Number.isInteger(n) || n <= 0 || n > 12000 || 32 + 64 * n > data.length)
      throw new RangeError('Düğüm sayısı geçersiz')
    if (nodes && (!(nodes instanceof Float64Array) || nodes.length !== n * 8))
      throw new RangeError('Konumlar eksik')
    const ptr = reserve(data.length)
    if (!ptr) throw new RangeError('Kare geçersiz')
    new Uint8Array(memory.buffer, ptr, data.length).set(data)
    if (nodes)
      new Uint8Array(memory.buffer, ptr + 32, nodes.byteLength).set(
        new Uint8Array(nodes.buffer, nodes.byteOffset, nodes.byteLength),
      )
    const length = solve()
    if (length !== 64 * n) throw new RangeError('Fizik adımı reddedildi')
    return new Float64Array(memory.buffer.slice(ptr, ptr + length))
  }
}

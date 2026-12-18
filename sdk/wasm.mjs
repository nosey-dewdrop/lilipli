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
      throw new RangeError('invalid input')
    const ptr = lilipli_draft_json(cm, waist, Number(fabric === 'firm'), flare)
    if (!ptr) throw new RangeError('invalid measurements')
    return JSON.parse(decoder.decode(new Uint8Array(memory.buffer, ptr, lilipli_json_len())))
  }
}

// Input is the portable step.bin produced by assembly.py. Never alias the
// caller's memory. A Wasm solve may resize linear memory and detach old views.
export async function createStepper(bytes) {
  const { instance } = await WebAssembly.instantiate(bytes)
  const { memory, lilipli_frame_buffer: reserve, lilipli_frame_solve: solve } = instance.exports
  if (!reserve || !solve) throw new Error('physics engine missing')
  return (input, nodes) => {
    const data = input instanceof Uint8Array ? input : new Uint8Array(input)
    if (data.length < 32 || data.length > 6000000) throw new RangeError('invalid frame size')
    const n = new DataView(data.buffer, data.byteOffset, data.byteLength).getFloat64(0, true)
    if (!Number.isInteger(n) || n <= 0 || n > 12000 || 32 + 64 * n > data.length)
      throw new RangeError('invalid node count')
    if (nodes && (!(nodes instanceof Float64Array) || nodes.length !== n * 8))
      throw new RangeError('missing positions')
    const ptr = reserve(data.length)
    if (!ptr) throw new RangeError('invalid frame')
    new Uint8Array(memory.buffer, ptr, data.length).set(data)
    if (nodes)
      new Uint8Array(memory.buffer, ptr + 32, nodes.byteLength).set(
        new Uint8Array(nodes.buffer, nodes.byteOffset, nodes.byteLength),
      )
    const length = solve()
    if (length !== 64 * n) throw new RangeError('physics step rejected')
    return new Float64Array(memory.buffer.slice(ptr, ptr + length))
  }
}

// A caller supplies the source digest from the selected editable design.
// Validate before running. Keep a private topology and advance in 8-tick batches.
export async function openFrame(solve, source, manifest, input) {
  const frame = Uint8Array.from(input instanceof ArrayBuffer ? new Uint8Array(input) : input)
  const { initial, solver, unit, checksum, ticks } = manifest
  if (
    frame.length < 32 ||
    frame.length > 6000000 ||
    solver !== 'native' ||
    unit !== 'mm' ||
    typeof source !== 'string' ||
    source !== checksum ||
    !Number.isInteger(ticks) ||
    ticks < 1 ||
    ticks > 10000 ||
    initial?.bytes !== frame.length ||
    initial.ticks !== Math.min(ticks, 8)
  )
    throw new RangeError('frame does not match selected version')
  const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', frame))
  if (Array.from(hash, (v) => v.toString(16).padStart(2, '0')).join('') !== initial.sha256)
    throw new RangeError('frame checksum mismatch')
  let rows
  return (count = ticks) => {
    if (!Number.isInteger(count) || count < 1 || count > 10000) throw new RangeError('invalid step count')
    let pending = rows
    for (let i = 0; i < count; i += 8) {
      new DataView(frame.buffer).setFloat64(24, Math.min(8, count - i), true)
      pending = solve(frame, pending)
    }
    rows = pending
    return rows.slice()
  }
}

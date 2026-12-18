import { readFileSync } from 'node:fs'
import { spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { fileURLToPath } from 'node:url'
import assert from 'node:assert/strict'
import { createStepper, openFrame } from '../sdk/wasm.mjs'

const [dir, swift] = process.argv.slice(2)
const bin = fileURLToPath(new URL('../target/release/', import.meta.url))
const wasm = readFileSync(bin + 'step.wasm')
const solve = await createStepper(wasm)
const programs = [[bin + 'lilipli', '--step']]
if (swift) programs.push([swift])
const data = readFileSync(dir + '/step.bin')
const frame = JSON.parse(readFileSync(dir + '/frame.json'))
assert.equal(frame.checksum, JSON.parse(readFileSync(dir + '/metrics.json')).checksum)
assert.equal(frame.initial.sha256, createHash('sha256').update(data).digest('hex'))
assert.equal(data.length, frame.initial.bytes)
assert.equal(data.readDoubleLE(24), Math.min(8, frame.ticks))
assert.ok(frame.nodes.length)
for (const bad of [data.subarray(0, -8), data.subarray(0, -1), Buffer.alloc(data.length)]) {
  assert.throws(() => solve(bad))
  for (const [file, ...args] of programs) {
    const res = spawnSync(file, args, { input: bad })
    assert.equal(res.status, 2)
    assert.equal(res.stdout.length, 0)
  }
}
let delta = 0,
  nodes
function compare(a, b) {
  assert.equal(a.length, b.length)
  for (let i = 0; i < a.length; i++) delta = Math.max(delta, Math.abs(a[i] - b[i]))
  assert.ok(delta <= 1e-6, 'frame divergence ' + delta)
}
for (let remaining = frame.ticks; remaining > 0; remaining -= 8) {
  const input = Buffer.from(data)
  input.writeDoubleLE(Math.min(remaining, 8), 24)
  const next = solve(input, nodes)
  if (nodes) input.set(new Uint8Array(nodes.buffer), 32)
  for (const [file, ...args] of programs) {
    const res = spawnSync(file, args, { input })
    assert.equal(res.status, 0, res.stderr.toString())
    compare(next, new Float64Array(Uint8Array.from(res.stdout).buffer))
  }
  nodes = next
}
compare(nodes, frame.nodes.flat())
const source = JSON.parse(readFileSync(dir + '/design.json')).source
const advance = await openFrame(solve, source, frame, data)
assert.throws(() => advance(0))
compare(advance(), nodes)
const corrupted = Buffer.from(data)
corrupted[72] ^= 1
for (const [digest, input] of [
  [source, corrupted],
  [source + 'x', data],
]) {
  await assert.rejects(openFrame(solve, digest, frame, input))
  if (swift) assert.equal(spawnSync(swift, [dir + '/frame.json', digest], { input }).status, 2)
}
if (swift) {
  const res = spawnSync(swift, [dir + '/frame.json', source], { input: data })
  assert.equal(res.status, 0)
  compare(new Float64Array(Uint8Array.from(res.stdout).buffer), nodes)
}
const {
  instance: { exports: api },
} = await WebAssembly.instantiate(wasm)
const ptr = api.lilipli_frame_buffer(data.length)
new Uint8Array(api.memory.buffer, ptr, data.length).set(data)
assert.equal(api.lilipli_frame_solve(), nodes.byteLength)
assert.equal(api.lilipli_frame_solve(), 0)
console.log({ ticks: frame.ticks, vertices: frame.nodes.length, swift: Boolean(swift), maxDelta: delta })

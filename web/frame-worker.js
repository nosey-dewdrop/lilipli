import { createStepper } from './wasm.mjs'

const engine = fetch('/step.wasm')
  .then((r) => {
    if (!r.ok) throw Error('WASM güncel değil. Fizik motorunu yeniden derleyin.')
    return r.arrayBuffer()
  })
  .then(createStepper)

let compiled
self.onmessage = async ({ data: { id, frame, nodes } }) => {
  try {
    if (frame) compiled = frame
    const solve = await engine
    const start = performance.now()
    const result = solve(compiled, nodes)
    self.postMessage({ id, result, ms: performance.now() - start }, [result.buffer])
  } catch (e) {
    self.postMessage({ id, error: e.message })
  }
}

import { createStepper } from './wasm.mjs'

const engine = fetch('/step.wasm')
  .then((r) => {
    if (!r.ok) throw Error('wasm is out of date. rebuild the physics engine.')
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

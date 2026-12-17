import {readFileSync} from 'node:fs'
import {execFileSync} from 'node:child_process'
import assert from 'node:assert/strict'
import {createEngine} from '../sdk/wasm.mjs'
const solve = await createEngine(readFileSync(process.argv[2]))
for (const opts of [[55,80,'soft',81],[39],[55,91],[55.2],[55,80,'x'],[2**32+55]]) {
  assert.throws(()=>solve(...opts),RangeError)
}
for (const args of [[55,80,'firm'],[63,77,'soft',60],[48,76,'firm',104]]) {
  const doc = solve(...args)
  const native = JSON.parse(execFileSync(process.argv[3],args.map(String),{maxBuffer:8e6}))
  assert.deepEqual(doc.spec,native.spec)
  assert.deepEqual(doc.cloth.faces,native.cloth.faces)
  assert.deepEqual(doc.template.panels.map(p=>p.id),native.template.panels.map(p=>p.id))
  assert.equal(doc.cloth.vertices.length,native.cloth.vertices.length)
  let delta = 0
  doc.cloth.vertices.forEach((v,i)=>v.forEach((x,j)=>{
    delta=Math.max(delta,Math.abs(x-native.cloth.vertices[i][j]))
  }))
  console.log('WASM vs native',args,delta,'m')
  assert(delta < 0.0001)
}

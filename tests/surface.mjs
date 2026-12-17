import {execFileSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'
import assert from 'node:assert/strict'
import {locate,fromPattern,sample,printShade} from '../web/surface.js'
const exe=fileURLToPath(new URL('../target/release/lilipli',import.meta.url))
for(const cm of [40,57,75]){
  const m=JSON.parse(execFileSync(exe,[String(cm),'83','soft'],{maxBuffer:8e6})).cloth
  for(const panel of ['front','back']){
    assert.equal(fromPattern(m,panel,1,1),null)
    for(const u of [0,.001,.207,.5,.733,.999,1])for(const v of [0,.138,.5,.748,1]){
      const coords=sample(m,panel,[u,v])
      const hit=fromPattern(m,panel,...coords)
      assert(hit,JSON.stringify({cm,panel,u,v}))
      const p=locate(m,hit)
      assert.equal(p.panel,panel)
      assert(Math.hypot(u-p.point[0],v-p.point[1])<1e-10)
      const xyz=sample(m,panel,p.point,m.vertices)
      for(let d=0;d<3;d++){
        const expected=m.faces[hit.face].reduce((r,i,k)=>r+hit.weights[k]*m.vertices[i][d],0)
        assert(Math.abs(expected-xyz[d])<1e-10)
      }
    }
  }
  for(let row=0;row<m.rows;row++){
    const i=2*row*m.columns
    for(const t of [.03,.25,.5,.94]){
      for(const side of [0,m.columns/2]){
        const left=i+2*((side+m.columns-1)%m.columns)+1,right=i+2*side
        assert.equal(printShade(m,left,'stripe')(1-t,0,t),printShade(m,right,'stripe')(1-t,t,0))
        assert.equal(printShade(m,right,'front')===null,side!==0)
      }
    }
  }
  console.log(cm,'cm: panel boundaries, interpolation and stripe phase passed')
}

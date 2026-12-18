// Node 22 + Chrome DevTools pipe. No automation package, network service or fixtures.
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {fileURLToPath} from 'node:url'
import {resolve,join} from 'node:path'
import fs from 'node:fs'
import assert from 'node:assert/strict'
import {setTimeout as wait} from 'node:timers/promises'

const root=fileURLToPath(new URL('../',import.meta.url))
const out=resolve(process.argv[2])
fs.mkdirSync(out)
const data=join(out,'versions')
const log=fs.openSync(join(out,'process.log'),'a')
const read=n=>JSON.parse(fs.readFileSync(join(data,'v'+n+'.json')))
const record=s=>fs.appendFileSync(join(out,'results.txt'),s+'\n')
record('Expected: 65 → 47 → 58 cm. Hem rises then falls by requested delta ± 25 mm. Same belt, avatar, seam pairs and initial file.')
let server,browser,session,seq=0,base
const pending=new Map(),errors=[]
function cdp(method,params={},sessionId=session){
  const id=++seq
  return new Promise((ok,fail)=>{
    const timer=setTimeout(()=>fail(Error(method+' timeout')),15000)
    pending.set(id,r=>{clearTimeout(timer);if(r.error)fail(Error(JSON.stringify(r.error)));else ok(r.result)})
    browser.stdio[3].write(JSON.stringify({id,method,params,sessionId})+'\0')
  })
}
async function evaluate(expression){
  const r=await cdp('Runtime.evaluate',{expression,returnByValue:true})
  if(r.exceptionDetails)throw Error(r.exceptionDetails.exception.description)
  return r.result.value
}
async function until(s){
  for(let i=0;i<200;i++){
    if(await evaluate(s))return
    await wait(50)
  }
  throw Error(s+' '+await evaluate('document.body.innerText'))
}
async function start(actor){
  server=spawn(join(root,'launch'),actor?['--actor',actor,'--port','0']:process.env.DEFAULT_PORT?[]:['--port','0'],{cwd:out,env:{...process.env,LILIPLI_HOME:data},stdio:['ignore','pipe',log]})
  const [buf]=await once(server.stdout,'data')
  base=buf.toString().match(/http:\/\/127.0.0.1:\d+/)[0]
  server.stdout.on('data',s=>fs.writeSync(log,s))
  record('start '+server.pid+' '+base)
  session=undefined
  browser=spawn(process.env.CHROME,['--remote-debugging-pipe','--no-first-run','--disable-background-networking','--disable-default-apps','--headless','--user-data-dir='+join(out,'browser'+server.pid)],{stdio:['ignore','ignore',log,'pipe','pipe']})
  let text=''
  browser.stdio[4].on('data',b=>{
    text+=b.toString()
    const rows=text.split('\0');text=rows.pop()
    for(const row of rows){
      const r=JSON.parse(row)
      if(r.method==='Runtime.exceptionThrown')errors.push(r.params.exceptionDetails.text)
      if(pending.has(r.id)){pending.get(r.id)(r);pending.delete(r.id)}
    }
  })
  const {targetId}=await cdp('Target.createTarget',{url:'about:blank'})
  session=(await cdp('Target.attachToTarget',{targetId,flatten:true})).sessionId
  await cdp('Runtime.enable')
  await cdp('Emulation.setDeviceMetricsOverride',{width:1360,height:840,deviceScaleFactor:1,mobile:false})
  await cdp('Page.navigate',{url:base+'/skirt'})
  await until('document.querySelector("#length")?.disabled===false')
}
async function stop(){
  if(browser && browser.exitCode===null){
    const done=once(browser,'exit')
    await cdp('Browser.close')
    const [code]=await done
    record('browser exit '+code)
    assert.equal(code,0)
  }
  if(server && server.exitCode===null){
    const done=once(server,'exit')
    server.kill('SIGINT')
    const [code]=await done
    record('server exit '+code)
    assert.equal(code,0)
  }
}
async function shot(name){
  const {data}=await cdp('Page.captureScreenshot',{format:'png'})
  fs.writeFileSync(join(out,name+'.png'),Buffer.from(data,'base64'))
}
async function mouse(type,x,y,buttons=0){
  await cdp('Input.dispatchMouseEvent',{type,x,y,buttons,button:'left',clickCount:1})
}
async function click(id,drag=0){
  const [x,y]=await evaluate('(()=>{let r=document.querySelector("'+id+'").getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()')
  await mouse('mousePressed',x,y,1)
  if(drag)await mouse('mouseMoved',x+drag,y,1)
  await mouse('mouseReleased',x+drag,y)
}
async function key(key,code){
  for(const type of ['keyDown','keyUp'])await cdp('Input.dispatchKeyEvent',{type,key,windowsVirtualKeyCode:code})
}
async function edit(cm){
  await click('#length')
  await key('End',35)
  for(let i=0;i<3;i++)await key('Backspace',8)
  await cdp('Input.insertText',{text:String(cm)})
  assert.equal(await evaluate('document.querySelector("#length").valueAsNumber'),cm)
  await click('#solve')
}
async function visible(cm,version){
  const state=(version?'version '+version:'draft')+' · '+cm+' cm'
  await until('document.querySelector("#state").textContent==='+JSON.stringify(state))
  const v=await evaluate(`(()=>{
    const p=document.querySelector('polygon[data-panel=front]').points
    const a=p[0], b=p[p.length-1], c=document.querySelector('canvas')
    return [document.querySelector('#length').valueAsNumber,Math.hypot(a.x-b.x,a.y-b.y),
      c.getContext('2d').getImageData(0,0,c.width,c.height).data.some(x=>x>0)]
  })()`)
  assert.equal(v[0],cm);assert.ok(Math.abs(v[1]-10*cm)<.001);assert.ok(v[2])
}
async function save(n,cm){
  await visible(cm,null)
  await click('#save')
  await visible(cm,n)
  assert.equal(await evaluate('document.querySelectorAll("circle.notch").length'),8)
  const d=read(n)
  assert.ok(d.template.lengths_m.every(([a,b])=>Math.abs(a-b)<.0001))
  assert.ok(Math.abs(d.template.lengths_m[0][0]*100-cm)<.00001)
  assert.deepEqual(d.band.vertices.slice(d.cloth.columns),d.cloth.vertices.slice(0,d.cloth.columns))
  assert.equal(d.parent,n-1)
  assert.equal(d.cm,cm)
  assert.equal(d.simulation.steps,180)
  assert.deepEqual(d.template.seams,read(1).template.seams)
  assert.deepEqual(d.template.panels.slice(0,2),read(1).template.panels.slice(0,2))
  assert.deepEqual(d.template.panels.map(p=>p.id),read(1).template.panels.map(p=>p.id))
  assert.deepEqual(d.avatar,read(1).avatar)
  assert.notDeepEqual(d.cloth.faces,read(n-1).cloth.faces)
  const y=doc=>doc.cloth.vertices.slice(-doc.cloth.columns).reduce((s,p)=>s+p[1],0)/doc.cloth.columns
  assert.ok(Math.abs(y(d)-y(read(n-1))+(cm-read(n-1).cm)/100)<.025)
  record(JSON.stringify({n,cm,hemY:y(d),strain:d.simulation.maxStrain,triangles:d.cloth.faces.length}))
}
try{
  await start()
  await visible(65,1)
  const first=fs.readFileSync(join(data,'v1.json'))
  record(JSON.stringify(read(1).simulation))
  await shot('before')
  await click('canvas')
  await until('document.querySelector("#pin")?.parentNode.firstChild.dataset.panel==="front"')
  await shot('picked')
  await click('canvas',100)
  await until('Math.abs(+document.querySelector("canvas").dataset.angle)>0.5')
  await shot('rotated')
  await click('#reset')
  await edit(47);await save(2,47);await shot('after')
  const preview=await evaluate('document.querySelector("canvas").toDataURL()')
  const second=fs.readFileSync(join(data,'v2.json'))
  await stop()
  await start()
  await visible(47,2)
  assert.equal(await evaluate('document.querySelector("canvas").toDataURL()')===preview,true)
  await shot('reopened')
  await edit(58);await save(3,58);await shot('third')
  await edit(99)
  await until('document.querySelector("#message").classList.contains("error")')
  assert.ok(await evaluate('document.querySelector("#save").disabled&&!document.querySelector("polygon")'))
  await shot('invalid')
  if(process.env.ISOLATED_COPY==='1'){
    const engine=join(root,'target/release/lilipli')
    fs.renameSync(engine,engine+'.paused')
    try{
      await edit(54)
      await until('document.querySelector("#message").innerText.includes("failed")')
      assert.ok(await evaluate('document.querySelector("#save").disabled&&!document.querySelector("polygon")'))
      await shot('engine-failure')
    }finally{fs.renameSync(engine+'.paused',engine)}
  }
  await click('#open');await click('#v3');await visible(58,3)
  await click('#open');await click('#v1');await visible(65,1)
  assert.deepEqual(fs.readFileSync(join(data,'v1.json')),first)
  assert.deepEqual(fs.readFileSync(join(data,'v2.json')),second)
  assert.equal(fs.readdirSync(data).length,3)
  if(process.env.EXTENDED==='1'){
    await cdp('Emulation.setDeviceMetricsOverride',{width:1360,height:1040,deviceScaleFactor:1,mobile:false})
    await cdp('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:out})
    for(const [id,value] of [['body','80'],['fabric','firm'],['print','stripe']]){
      await evaluate(`(()=>{const e=document.getElementById('${id}');e.value='${value}';e.dispatchEvent(new Event('change',{bubbles:true}))})()`)
    }
    await until('document.querySelector("#message").textContent.includes("estimated")')
    await edit(55);await visible(55,null)
    await click('#pen')
    const [x,y]=await evaluate('(()=>{let r=document.querySelector("canvas").getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()')
    await mouse('mousePressed',x-54,y,1)
    for(let i=0;i<32;i++)await mouse('mouseMoved',x-54+3*i,y+18*Math.sin(i/9),1)
    await mouse('mouseReleased',x+39,y,0)
    await until('document.querySelector("polyline")?.points.length>10')
    await shot('stroke')
    await click('#undo');await visible(55,null)
    assert.equal(await evaluate('document.querySelectorAll("polyline").length'),0)
    await click('#redo');await visible(55,null)
    await until('document.querySelector("polyline")?.points.length>10')
    await click('#save');await visible(55,4)
    const v=read(4)
    assert.equal(v.spec.body_cm,80)
    assert.equal(v.spec.fabric,'firm')
    assert.equal(v.print,'stripe')
    assert.equal(v.lines[0].panel,'front')
    await click('#star');await until('document.querySelector("#matches button")?.textContent.includes("55 cm")')
    await click('#file');await click('#export')
    const file=join(out,'lilipli-v4.lilipli.json')
    for(let i=0;i<100&&!fs.existsSync(join(out,'lilipli-v4.zip'));i++)await wait(100)
    assert.ok(fs.existsSync(file)&&fs.existsSync(join(out,'lilipli-v4.zip')))
    await shot('graded')
    await click('#scene')
    const glb=join(out,'lilipli-v4.glb')
    for(let i=0;i<100&&!fs.existsSync(glb);i++)await wait(100)
    const scene=fs.readFileSync(glb)
    assert.equal(scene.toString('ascii',0,4),'glTF')
    const tree=JSON.parse(scene.toString('utf8',20,20+scene.readUInt32LE(12)))
    assert.equal(tree.extras.checksum,v.checksum)
    assert.equal(tree.meshes.length,7)
    await click('#centre');await click('#export')
    const splitFile=join(out,'lilipli-v4-6p.zip')
    for(let i=0;i<100&&!fs.existsSync(splitFile);i++)await wait(100)
    assert.ok(fs.existsSync(splitFile))
    await stop();await start()
    await visible(55,4)
    await until('document.querySelector("polyline")?.points.length>10')
    await edit(61);await visible(61,null)
    await click('#save');await visible(61,5)
    assert.deepEqual(read(5).lines,v.lines)
    assert.notEqual(read(5).cloth.rows,v.cloth.rows)
    const {root:page}=await cdp('DOM.getDocument')
    const {nodeId}=await cdp('DOM.querySelector',{nodeId:page.nodeId,selector:'#upload'})
    await cdp('DOM.setFileInputFiles',{nodeId,files:[file]})
    await visible(55,6)
    assert.deepEqual(read(6).cloth,v.cloth)
    assert.deepEqual(read(6).lines,v.lines)
    assert.equal(read(6).source,v.checksum)
    await shot('imported')
    await click('#cut');await visible(55,null)
    await until('document.querySelector("#info").innerText.includes("front-upper")')
    await shot('cut')
    await click('#undo');await visible(55,null)
    assert.equal(await evaluate('document.querySelector("polyline.seam")'),null)
    await click('#redo');await visible(55,null)
    await until('document.querySelector("polyline.seam")')
    await click('#undo');await visible(55,null)
    const beforePin=await evaluate('document.querySelector("canvas").toDataURL()')
    const [px,py]=await evaluate(`(()=>{
      const svg=document.querySelector('[data-panel="front"]')
      const pt=new DOMPoint(0,304).matrixTransform(svg.getScreenCTM())
      return [pt.x,pt.y]
    })()`)
    await mouse('mousePressed',px,py,1)
    await mouse('mouseReleased',px,py)
    await until('document.querySelectorAll("polyline").length===2')
    await wait(120)
    assert.notEqual(await evaluate('document.querySelector("canvas").toDataURL()'),beforePin)
    await click('#pen')
    const [cx,cy]=await evaluate('(()=>{let r=document.querySelector("canvas").getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()')
    for(const [type,force,dx] of [['mousePressed',.2,0],['mouseMoved',.8,15],['mouseReleased',0,15]]){
      await cdp('Input.dispatchMouseEvent',{type,force,x:cx+dx,y:cy+24,pointerType:'pen',button:'left',buttons:force?1:0,clickCount:1})
    }
    await click('#save');await visible(55,7)
    const guides=read(7).lines
    assert.equal(guides[1].panel,'front')
    assert(Math.abs(guides[1].points[0][0]-.5)<.01)
    assert(Math.abs(guides[1].points[0][1]-.476)<.01)
    assert(guides[2].points.some(pt=>pt[2]>.75)&&guides[2].points.some(pt=>pt[2]<.25))
    for(const [width,height] of [[820,1180],[390,844]]){
      await cdp('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:true})
      await wait(200)
      assert(await evaluate('document.documentElement.scrollWidth<=innerWidth'))
      await shot('viewport-'+width)
    }
    await cdp('Emulation.setDeviceMetricsOverride',{width:1360,height:1040,deviceScaleFactor:1,mobile:false})
    await wait(200)
    await click('#open');await click('#v6');await visible(55,6)
    await click('#cut');await visible(55,null);await click('#save');await visible(55,8)
    await cdp('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:out})
    await click('#export')
    // Download policy lives in the browser process and is reset on restart.
    const cutFile=join(out,'lilipli-v8.zip')
    for(let i=0;i<100&&!fs.existsSync(cutFile);i++)await wait(100)
    assert.ok(fs.existsSync(cutFile))
    const cut=read(8).cuts.front
    assert.deepEqual(cut.join.pair,['front-upper.cut','front-lower.cut'])
    await stop();await start()
    await visible(55,8);await until('document.querySelector("polyline.seam")')
    await edit(60);await visible(60,null);await click('#save');await visible(60,9)
    assert(read(9).cuts.front.join.length_m>cut.join.length_m)
    assert.deepEqual(read(9).lines,read(8).lines)
    await evaluate('window.scrollTo(0,0)')
    await evaluate('(()=>{const e=document.getElementById("flare");e.value="104";e.dispatchEvent(new Event("change"))})()')
    await click('#solve');await visible(60,null);await click('#save');await visible(60,10)
    const wide=read(10)
    assert.equal(wide.spec.sector_rad,1.04)
    assert.equal(wide.cm,read(9).cm)
    assert.deepEqual(wide.template.panels.slice(0,2),read(9).template.panels.slice(0,2))
    assert.deepEqual(wide.lines,read(9).lines)
    assert.deepEqual(wide.template.seams,read(9).template.seams)
    assert.notDeepEqual(wide.cloth.vertices,read(9).cloth.vertices)
    assert(Math.abs(wide.template.hem_m-read(9).template.hem_m-.264)<.0001)
    await shot('wide')
    record('PASS cut, undo, redo, export, restart, resize, flare')
    record('PASS reverse pattern pick, pen pressure and tablet/phone viewport widths')
    record('PASS grade, fabric, stripe, stroke, undo, redo, favorites, export, restart, remesh, import')
  }
  if(process.env.REFERENCE){
    await cdp('Emulation.setDeviceMetricsOverride',{width:1360,height:1040,deviceScaleFactor:1,mobile:false})
    async function scrollToElement(selector){
      await evaluate('document.querySelector('+JSON.stringify(selector)+').scrollIntoView({block:"center"})')
      await wait(100)
    }
    await scrollToElement('summary');await click('summary')
    await scrollToElement('#empty');await click('#empty')
    await until('document.querySelector("#state").textContent==="empty scene"')
    await click('#create')
    await until('document.querySelector("#state").textContent.startsWith("version")')
    const afterBlank=fs.readdirSync(data).filter(x=>/^v[0-9]+[.]json$/.test(x)).length
    assert.equal(read(afterBlank).parent,null)
    assert.deepEqual(read(afterBlank).lines,[])
    const {root:page}=await cdp('DOM.getDocument')
    const {nodeId}=await cdp('DOM.querySelector',{nodeId:page.nodeId,selector:'#picture'})
    await cdp('DOM.setFileInputFiles',{nodeId,files:[resolve(process.env.REFERENCE)]})
    await until('!document.querySelector("#photo").hidden')
    await scrollToElement('#detect')
    await click('#detect')
    await until('document.querySelector("#photo").getContext("2d").getImageData(0,0,471,470).data.some((x,i,a)=>i%4===0&&x===224&&a[i+1]===87&&a[i+2]===34)')
    assert(await evaluate('document.querySelector("#useRef").disabled'))
    await evaluate('document.querySelector("#mode").value="ruler"')
    await scrollToElement('#photo')
    const [x,y]=await evaluate('(()=>{let r=document.querySelector("#photo").getBoundingClientRect();return [r.x,r.y]})()')
    for(const dy of [42,463]){
      await mouse('mousePressed',x+230,y+dy,1)
      await mouse('mouseReleased',x+230,y+dy)
    }
    await click('#rulerCm')
    await cdp('Input.insertText',{text:'49'})
    await until('!document.querySelector("#useRef").disabled')
    await shot('reference')
    await click('#useRef')
    await visible(50,afterBlank+1)
    assert.equal(read(afterBlank+1).parent,null)
    assert(!('rgb' in read(afterBlank+1)))
    record('PASS blank, reference calibration and independent new design')
  }
  assert.deepEqual(errors,[])
  await stop()
  if(process.env.SOCIAL==='1'){
    const go=async selector=>{
      await evaluate('document.querySelector('+JSON.stringify(selector)+').scrollIntoView({block:"center"})')
      await wait(50)
      await click(selector)
    }
    await start('ada')
    await visible(65,1)
    await edit(53);await visible(53,null);await click('#save');await visible(53,2)
    await go('#title')
    await cdp('Input.insertText',{text:'summer collection'})
    await evaluate('document.querySelector("#scope").value="public"')
    await go('#allow');await go('#publish')
    await until('document.querySelector(".remix")')
    await stop()
    await start('deniz')
    await visible(65,1)
    await until('document.querySelector(".remix")')
    await go('.collect')
    await until('document.querySelector("#notice").innerText.includes("added")')
    await go('.follow')
    await until('document.querySelector("#notice").innerText.includes("following")')
    await shot('discover')
    await go('.remix')
    await visible(53,2)
    await until('document.querySelector("#credit").innerText.includes("@ada")')
    await evaluate('window.scrollTo(0,0)')
    await edit(62);await visible(62,null);await click('#save');await visible(62,3)
    await shot('derived')
    await stop()
    const user=(who,n)=>JSON.parse(fs.readFileSync(join(data,'profiles',who,'v'+n+'.json')))
    assert.equal(user('ada',2).cm,53)
    assert.equal(user('deniz',3).credit.source,user('ada',2).checksum)
    assert.deepEqual(errors,[])
    record('PASS local discovery, save, follow, remix and attribution')
  }
  if(!fs.existsSync(join(root,'hem-model.json'))){
    const logData=fs.readFileSync(join(out,'process.log'),'utf8')
    assert(!logData.includes('POST /estimate')&&!logData.includes(' 500 '))
    record('PASS no requests for missing model')
  }
  record('PASS')
} catch(err){
  record(String(err))
  if(session)await shot('failure').catch(()=>{})
  throw err
} finally {await stop()}

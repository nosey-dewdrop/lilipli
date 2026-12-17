import {reference} from './reference.js'
import {sample,locate,fromPattern} from './surface.js'
import {viewport} from './view.js'
const $=id=>document.getElementById(id)
const view=viewport(document.querySelector('canvas'),mark,trace)
const input=$('length'), select=$('versions')
let empty=false,estimate=false
let current, baseline, ticket=0, url
$('reset').onclick=view.reset

const clone=x=>JSON.parse(JSON.stringify(x))
let lines=[],drawing=false,dirty=false,history=[],future=[],split=true
for(let n=68;n<=90;n++)$('body').add(new Option(String(n),n))
function recipe(){
  return {cm:input.valueAsNumber,body:+$('body').value,flare:+$('flare').value,fabric:$('fabric').value,print:$('print').value,lines:clone(lines)}
}
function settings(d){
  return {cm:d.cm,body:d.spec.body_cm||0,flare:Math.round(d.spec.sector_rad*100),fabric:d.spec.fabric||'soft',print:d.print||'plain',lines:clone(d.lines||[])}
}
function set(r){
  input.value=r.cm
  $('body').value=r.body
  $('flare').value=r.flare||82
  $('fabric').value=r.fabric
  $('print').value=r.print
  lines=clone(r.lines)
}
function remember(r){
  if(JSON.stringify(r)!==JSON.stringify(history.at(-1))){
    history.push(clone(r))
    if(history.length>25)history.shift()
  }
}
function mark(hit){
  $('pin')?.remove()
  if(!hit||!current)return
  const mesh=current.cloth,{panel,point}=locate(mesh,hit)
  const [x,y]=sample(mesh,panel,point)
  const pin=document.createElementNS('http://www.w3.org/2000/svg','circle')
  for(const [k,v] of Object.entries({cx:1000*x,cy:1000*y,r:26,fill:'#cb4b25',stroke:'white','stroke-width':6}))pin.setAttribute(k,v)
  pin.id='pin'
  document.querySelector('[data-panel="'+panel+'"]').parentNode.append(pin)
}
function paint(){
  const shown=lines.map(l=>l.cut&&current.cuts?.[l.panel]?{...l,points:current.cuts[l.panel].uv}:l)
  view.lines(shown)
  $('pattern').querySelectorAll('polyline').forEach(p=>p.remove())
  shown.forEach(l=>{
    const p=document.createElementNS('http://www.w3.org/2000/svg','polyline')
    const pts=l.points.map(uv=>sample(current.cloth,l.panel,uv).map(v=>1000*v).join(','))
    if(l.cut)p.classList.add('seam')
    p.setAttribute('points',pts.length===1?pts[0]+' '+pts[0]:pts.join(' '))
    document.querySelector('[data-panel="'+l.panel+'"]').parentNode.append(p)
  })
}
function trace(hit,pressure,first){
  if(!current)return
  if(!hit){split=true;return}
  const {panel,point}=locate(current.cloth,hit)
  if(first||split||lines.at(-1)?.panel!==panel){
    if(lines.length>=64)return message('Çizgi sınırına ulaşıldı.',true)
    remember(recipe())
    future=[]
    lines.push({panel,points:[]})
    split=false
  }
  const pts=lines.at(-1).points
  if(pts.length>=512)return
  pts.push([...point,pressure||.5])
  dirty=true
  $('state').textContent='Çizim · Taslak'
  message('Çizgiyi kaydetmek için yeni sürüm oluşturun.')
  paint()
  controls(false)
}
$('pen').onclick=()=>{
  drawing=!drawing
  view.setDrawing(drawing)
  $('pen').classList.toggle('active',drawing)
  $('pen').textContent=drawing?'Döndür':'Çiz'
}
$('pattern').onclick=e=>{
  const id=e.target.dataset.panel
  if(!current||!['front','back'].includes(id))return
  const q=new DOMPoint(e.clientX,e.clientY).matrixTransform(e.target.getScreenCTM().inverse())
  trace(fromPattern(current.cloth,id,q.x/1000,q.y/1000),.9,true)
}
function pattern(doc){
  const svg=$('pattern')
  const labels=['Ön kemer','Arka kemer','Ön etek','Arka etek']
  let paths='',sheet=''
  doc.template.panels.forEach(({id,points},i)=>{
    const x=i<2?360+i*850:950, y=[140,140,365,1260][i]
    const coords=points.map(([a,b])=>[a*1000,b*1000].join(',')).join(' ')
    const poly='<polygon data-panel="'+id+'" points="'+coords+'"/>'
    const marks=(doc.template.notches||[]).filter(m=>m.edge.split('.')[0]===id)
    const circles=r=>marks.map(m=>{
      const [x,y]=m.point_m
      return '<circle class="notch" cx="'+x*1000+'" cy="'+y*1000+'" r="'+r+'"/>'
    }).join('')
    paths+='<g transform="translate('+x+' '+y+')">'+poly+circles(14)+
      '<text x="'+(i<2?205:0)+'" y="'+(i<2?-40:220)+'">'+labels[i]+'</text>'+
      (i>=2?'<text x="0" y="304">'+doc.cm+' cm</text>':'')+'</g>'
    sheet+='<g transform="translate('+x+' '+y+')">'+poly+circles(1.5)+'</g>'
  })
  svg.innerHTML=paths
  svg.dataset.cm=doc.cm
  if(url)URL.revokeObjectURL(url)
  const data='<svg xmlns="http://www.w3.org/2000/svg" width="1900mm" height="2160mm" viewBox="0 0 1900 2160" stroke="black" stroke-width=".35" fill="none">'+sheet+'</svg>'
  url=URL.createObjectURL(new Blob([data],{type:'image/svg+xml'}))
  $('download').href=url
  $('download').download='lilipli-'+doc.cm+'cm-'+(doc.version||'taslak')+'.svg'
  $('download').hidden=!!doc.cuts
  $('belt').textContent=Math.round(doc.spec.waist_m*100)+' cm'
  $('ratio').textContent=Math.round(100*doc.template.hem_m)+' cm'
  $('info').textContent=doc.template.panels.length+' parça · '+doc.template.seams.length+' dikiş'+(doc.template.notches?' · 4 çentik çifti':'')+' · Paysız'
}
$('cut').onclick=()=>{
  const last=lines.at(-1)
  if(!last||!current)return
  remember(recipe())
  future=[]
  if(last.cut)delete last.cut
  else last.cut=true
  solve()
}
function controls(busy){
  input.disabled=busy||!baseline
  $('solve').disabled=busy||!baseline||empty
  $('save').disabled=busy||!current||(!current.token&&!dirty)||current.cm!==input.valueAsNumber
  for(const k of ['body','fabric','print','flare'])$(k).disabled=busy||!baseline
  for(const k of ['file','export','scene','star','publish'])$(k).disabled=busy||dirty||!current?.version
  $('undo').disabled=busy||!history.length
  $('redo').disabled=busy||!future.length
  $('pen').disabled=busy||!current
  $('cut').disabled=busy||!current||!lines.length
  $('cut').textContent=lines.at(-1)?.cut?'İze dön':'İzi kes'
  $('centre').disabled=!!current?.cuts
  if(current?.cuts)$('centre').checked=false
  $('load').disabled=busy
  $('create').disabled=$('empty').disabled=busy
  if(busy){select.hidden=true;$('open').setAttribute('aria-expanded',false)}
  $('open').disabled=busy
}
function message(text,error=false){
  $('message').textContent=text
  $('message').classList.toggle('error',error)
}
function clear(){
  current=null
  $('credit').textContent=''
  view.show(null)
  $('pattern').replaceChildren()
  delete $('pattern').dataset.cm
  $('download').hidden=true
  $('ratio').textContent='—'
  $('belt').textContent='—'
  $('info').textContent='Dikiş çizgileri · cm'
}
async function request(path,body){
  const id=++ticket
  controls(true)
  if(path!='/save')clear()
  $('state').textContent=path=='/save'?'Kaydediliyor…':'Hesaplanıyor…'
  message('Lütfen bekleyin…')
  try{
    const res=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
    const data=await res.json()
    if(ticket!==id)return
    if(!res.ok)throw Error(data.error)
    estimate=data.estimate
    const d=data.document
    if(data.actor&&$('social').hidden){
      $('social').hidden=false
      $('profile').textContent='@'+data.actor
      discover()
    }
    $('credit').textContent=d.credit?'Kaynak @'+d.credit.author+' · v'+d.credit.version:''
    if((body.cm && d.cm!==body.cm)||(body.version && d.version!==body.version))throw Error('Sürüm uyuşmazlığı.')
    empty=false
    dirty=false
    if(d.version){history=[];future=[]}
    set(settings(d))
    view.show(d)
    pattern(d)
    if(d.cuts){
      const ids=Object.values(d.cuts).flatMap(x=>x.panels.map(p=>p.id))
      $('info').textContent=(d.template.panels.length+ids.length/2)+' parça · '+ids.join(' + ')
    }
    current=d
    paint()
    if(d.version)baseline=d
    input.value=d.cm
    select.replaceChildren(...data.versions.map(n=>{
      const button=document.createElement('button')
      button.id='v'+n
      button.textContent='Sürüm '+n+(n===baseline.version?' ✓':'')
      button.onclick=()=>request('/open',{version:n})
      return button
    }))
    $('state').textContent=(d.version?'Sürüm '+d.version:'Taslak')+' · '+d.cm+' cm'
    message(d.version?(d.parent?'Sürüm '+d.parent+' üzerinden kaydedildi.':'Başlangıç sürümü korundu.'):'Önizleme hazır. Kaydederek yeni bir sürüm oluşturun.')
  }catch(e){
    if(ticket!==id)return
    clear()
    $('state').textContent='Sonuç yok'
    message(e.message||'Bağlantı kurulamadı.',true)
  }finally{if(ticket===id)controls(false)}
}
async function post(path,body){
  const response=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
  if(!response.ok)throw Error((await response.json()).error)
  return response
}
input.oninput=$('flare').onchange=$('body').onchange=$('fabric').onchange=$('print').onchange=()=>{
  if(current)remember({...settings(current),lines:clone(lines)})
  future=[]
  ++ticket
  $('state').textContent='Değişiklik bekliyor'
  clear()
  controls(false)
  message('Yeni ölçüyü görmek için görünümü güncelleyin.')
  const id=ticket
  if(!estimate||empty||$('flare').value!=='82')return
  post('/estimate',recipe()).then(r=>r.json()).then(p=>{
    if(id===ticket&&Number.isFinite(p.mm))message('Tahmini etek yüksekliği '+(p.mm/10).toFixed(1)+' cm. Döküm için güncelleyin.')
  }).catch(()=>{})
}
document.querySelector('form').onsubmit=e=>{
  e.preventDefault()
  const cm=input.valueAsNumber
  if(!Number.isInteger(cm)||cm<40||cm>75){
    clear()
    controls(false)
    $('state').textContent='Geçersiz ölçü'
    message('40 ile 75 arasında tam santimetre girin.',true)
    return
  }
  if(empty)create(cm)
  else solve()
}
function solve(){
  return request('/solve',{cm:input.valueAsNumber,parent:baseline.version,recipe:recipe()})
}
$('save').onclick=async()=>{
  if(dirty)await solve()
  if(current?.token)await request('/save',{cm:current.cm,parent:baseline.version,token:current.token})
}
function move(src,dest){
  const r=recipe()
  if(Number.isInteger(r.cm)&&r.cm>=40&&r.cm<=75)dest.push(r)
  set(src.pop())
  solve()
}
$('undo').onclick=()=>move(history,future)
$('redo').onclick=()=>move(future,history)
for(const key of ['export','file','scene'])$(key).onclick=async()=>{
  const {version,checksum}=current
  try{
    const centre=key==='export'&&$('centre').checked
    const r=await post('/'+key,{version,checksum,centre})
    const link=document.createElement('a')
    link.href=URL.createObjectURL(await r.blob())
    link.download='lilipli-v'+version+(centre?'-6p':'')+(key==='file'?'.lilipli.json':key==='scene'?'.glb':'.zip')
    link.click()
    setTimeout(()=>URL.revokeObjectURL(link.href),3000)
  }catch(e){message(e.message,true)}
}
$('load').onclick=()=>$('upload').click()
$('upload').onchange=async e=>{
  const file=e.target.files[0]
  if(!file)return
  try{
    if(file.size>2097152)throw Error()
    await request('/import',{packet:JSON.parse(await file.text())})
  }catch{message('Tasarım dosyası okunamadı.',true)}
  e.target.value=''
}
async function shelf(version){
  try{
    const data=await (await post('/shelf',{version,q:$('search').value})).json()
    $('matches').replaceChildren(...data.document.map(item=>{
      const b=document.createElement('button')
      b.textContent=item.title
      b.onclick=()=>request('/open',{version:item.version})
      return b
    }))
  }catch(e){message(e.message,true)}
}
$('star').onclick=()=>shelf(current.version)
$('search').oninput=()=>shelf()
$('search').onfocus=()=>shelf()
$('open').onclick=()=>{
  if(!baseline)return request('/open',{})
  select.hidden=!select.hidden
  $('open').setAttribute('aria-expanded',!select.hidden)
}
document.addEventListener('click',event=>{
  if(!event.target.closest('.history')){
    select.hidden=true
    $('open').setAttribute('aria-expanded',false)
  }
})
request('/open',{})

let searchTicket=0
async function network(path,body){
  const res=await post('/'+path,body)
  return (await res.json()).document
}
function notice(msg){$('notice').textContent=msg}
async function discover(){
  const id=++searchTicket
  const filter=$('filter').value
  try{
    const posts=await network('discover',{q:$('query').value,collection:filter==='wardrobe'?filter:null,following:filter==='follow'})
    if(id!==searchTicket)return
    $('posts').replaceChildren(...posts.map(p=>{
      const card=document.createElement('article')
      const title=document.createElement('b')
      title.textContent=p.title
      const info=document.createElement('p')
      const source=p.credit?' · Kaynak @'+p.credit.author+' v'+p.credit.version:''
      info.textContent='@'+p.author+' · v'+p.version+' · '+p.cm+' cm'+source+(p.visibility==='private'?' · Özel':'')
      if(p.outline.length){
        const thumb=document.createElement('canvas')
        thumb.width=100
        thumb.height=90
        const ctx=thumb.getContext('2d')
        ctx.beginPath()
        p.outline.forEach(([x,y])=>ctx.lineTo(x,y))
        ctx.closePath()
        ctx.fillStyle='#2b9284'
        ctx.fill()
        ctx.clip()
        if(p.print!=='plain'){
          ctx.fillStyle='#f4d792'
          for(let y=5;y<90;y+=5)ctx.fillRect(0,y,100,1.2)
        }
        card.append(thumb)
      }
      card.append(title,info)
      function action(label,cls,fn){
        const b=document.createElement('button')
        b.textContent=label
        b.className=cls
        b.onclick=async()=>{try{await fn()}catch(e){notice(e.message)}}
        card.append(b)
      }
      action('Gardıroba ekle','collect',async()=>{await network('collect',{id:p.id});notice('Gardıroba eklendi.')})
      if(p.author!=$('profile').textContent.slice(1)){
        action('Takip et','follow',async()=>{await network('follow',{author:p.author});notice('Takip edildi.');await discover()})
      }
      if(p.remix&&p.visibility==='public'){
        action('Kopyamı aç','remix',async()=>{
          if($('open').disabled)return
          await request('/remix',{id:p.id})
          $('state').scrollIntoView({block:'center'})
        })
      }
      return card
    }))
    if(!posts.length)notice('Sonuç bulunamadı.')
  }catch(e){notice(e.message)}
}
$('publish').onclick=async()=>{
  if(!current?.version)return
  const {version,checksum}=current
  try{
    await network('publish',{version,checksum,title:$('title').value,visibility:$('scope').value,remix:$('allow').checked})
    notice('Sürüm kaydedildi.')
    $('allow').checked=false
    $('scope').value='private'
    await discover()
  }catch(e){notice(e.message)}
}
$('refresh').onclick=$('filter').onchange=()=>{notice('');discover()}

function create(cm){
  if($('create').disabled)return
  const r={...recipe(),cm,lines:[]}
  request('/new',{recipe:r}).then(()=>$('state').scrollIntoView({block:'center'}))
}
$('empty').onclick=()=>{
  ++ticket
  clear()
  lines=[];history=[];future=[];dirty=false
  empty=true
  $('state').textContent='Boş sahne'
  controls(false)
  $('solve').disabled=true
  message('Ölçülerden etek ekle ile yeni bir tasarım başlat.')
}
$('create').onclick=()=>create(input.valueAsNumber)
reference(create)

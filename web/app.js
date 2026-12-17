import {viewport} from './view.js'
const $=id=>document.getElementById(id)
const view=viewport(document.querySelector('canvas'),mark)
const input=$('length'), select=$('versions')
let current, baseline, ticket=0, url
$('reset').onclick=view.reset

// A welded side has two material coordinates. Resolve the panel from the face,
// then use panel-local columns, including the duplicate endpoint of the arc.
function mark(hit){
  $('pin')?.remove()
  if(!hit||!current)return
  const mesh=current.cloth, n=mesh.columns
  const col=Math.floor(hit.face/2)%n
  const [id,[first,last]]=Object.entries(mesh.panels).find(([,range])=>col>=range[0]&&col<range[1])
  const coords=mesh.faces[hit.face].map(i=>{
    const j=Math.floor(i/n)
    const k=(i%n-first+n)%n
    return mesh.local_m[j*(last-first+1)+k]
  })
  const pin=document.createElementNS('http://www.w3.org/2000/svg','circle')
  for(const [axis,key] of ['cx','cy'].entries()){
    pin.setAttribute(key,1000*coords.reduce((v,p,i)=>v+p[axis]*hit.weights[i],0))
  }
  pin.id='pin'
  pin.setAttribute('r','26')
  pin.setAttribute('fill','#cb4b25')
  pin.setAttribute('stroke','white')
  pin.setAttribute('stroke-width','6')
  document.querySelector('[data-panel="'+id+'"]').parentNode.append(pin)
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
  $('download').hidden=false
  $('ratio').textContent=Math.round(100*doc.template.hem_m)+' cm'
  $('info').textContent=doc.template.panels.length+' parça · '+doc.template.seams.length+' dikiş'+(doc.template.notches?' · 4 çentik çifti':'')+' · Paysız'
}
function controls(busy){
  input.disabled=busy||!baseline
  $('solve').disabled=busy||!baseline
  $('save').disabled=busy||!current?.token||current.cm!==input.valueAsNumber
  if(busy){select.hidden=true;$('open').setAttribute('aria-expanded',false)}
  $('open').disabled=busy
}
function message(text,error=false){
  $('message').textContent=text
  $('message').classList.toggle('error',error)
}
function clear(){
  current=null
  view.show(null)
  $('pattern').replaceChildren()
  delete $('pattern').dataset.cm
  $('download').hidden=true
  $('ratio').textContent='—'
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
    const d=data.document
    if((body.cm && d.cm!==body.cm)||(body.version && d.version!==body.version))throw Error('Sürüm uyuşmazlığı.')
    view.show(d)
    pattern(d)
    current=d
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
input.oninput=()=>{
  ++ticket
  $('state').textContent='Değişiklik bekliyor'
  clear()
  controls(false)
  message('Yeni ölçüyü görmek için görünümü güncelleyin.')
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
  request('/solve',{cm,parent:baseline.version})
}
$('save').onclick=()=>request('/save',{cm:current.cm,parent:baseline.version,token:current.token})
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

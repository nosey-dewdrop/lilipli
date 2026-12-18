// The original file never leaves the browser. Only a reduced RGB frame may
// be sent to this loopback editor when the user explicitly requests analysis.
export function reference(start){
  const $=id=>document.getElementById(id)
  const canvas=$('photo'),ctx=canvas.getContext('2d')
  let image,box,first,ruler,serial=0
  function report(msg){$('refStatus').textContent=msg}
  function reset(){
    first=box=ruler=null
    ++serial
    paint()
  }
  function paint(){
    if(!image)return
    ctx.putImageData(image,0,0)
    ctx.lineWidth=3
    if(box){
      ctx.strokeStyle='#e05722'
      ctx.strokeRect(box[0],box[1],box[2]-box[0],box[3]-box[1])
    }
    if(ruler){
      ctx.strokeStyle='#11df9b'
      ctx.beginPath();ctx.moveTo(...ruler[0]);ctx.lineTo(...ruler[1]);ctx.stroke()
    }
    if(first){
      ctx.fillStyle='#ff951f'
      ctx.fillRect(first[0]-4,first[1]-4,8,8)
    }
    const kind=$('kind').value,scale=$('rulerCm').valueAsNumber
    const px=ruler&&Math.hypot(...ruler[0].map((x,i)=>x-ruler[1][i]))
    const value=box&&px>1&&scale>0&&kind!=='worn'?(box[3]-box[1])*scale/px:null
    $('useRef').disabled=!(value&&kind==='flat'&&Math.round(value)>=40&&Math.round(value)<=75)
    $('useRef').dataset.cm=value?Math.round(value):''
    report(kind==='worn'?'length unavailable due to perspective and hidden areas.':
      value?'selection height '+value.toFixed(1)+' cm.'+(kind==='paper'?' this measures the paper pattern.':' only use a selection from below the waistband to the hem.'):
      'mark a scale and outline in the same plane for cm.')
  }
  $('picture').onchange=async e=>{
    const f=e.target.files[0]
    if(!f)return
    image=null;canvas.hidden=true;$('useRef').disabled=true
    const id=++serial
    try{
      if(f.size>15000000||!['image/png','image/jpeg','image/webp'].includes(f.type))throw Error()
      const photo=await createImageBitmap(f)
      if(id!==serial){photo.close();return}
      const k=Math.min(1,640/Math.max(photo.width,photo.height))
      canvas.width=Math.round(k*photo.width);canvas.height=Math.round(k*photo.height)
      ctx.drawImage(photo,0,0,canvas.width,canvas.height)
      photo.close()
      image=ctx.getImageData(0,0,canvas.width,canvas.height)
      canvas.hidden=false
      reset()
    }catch{report('choose a png, jpeg or webp up to 15 mb.')}
  }
  $('kind').onchange=reset
  $('rulerCm').oninput=paint
  $('mode').onchange=()=>{first=null;paint()}
  canvas.onclick=e=>{
    ++serial
    const r=canvas.getBoundingClientRect()
    const p=[(e.clientX-r.left)*canvas.width/r.width,(e.clientY-r.top)*canvas.height/r.height]
    if(!first)first=p
    else{
      if($('mode').value==='ruler')ruler=[first,p]
      else box=[Math.min(first[0],p[0]),Math.min(first[1],p[1]),Math.max(first[0],p[0]),Math.max(first[1],p[1])]
      first=null
    }
    paint()
  }
  $('detect').onclick=async()=>{
    if(!image)return report('choose a photo first.')
    const id=++serial
    let bytes=''
    for(let i=0;i<image.data.length;i+=4)bytes+=String.fromCharCode(...image.data.subarray(i,i+3))
    try{
      const res=await fetch('/reference',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({width:canvas.width,height:canvas.height,rgb:btoa(bytes),kind:$('kind').value,method:$('method').value})})
      const data=await res.json()
      if(id!==serial)return
      if(!res.ok)throw Error(data.error)
      box=data.box;first=null;paint()
    }catch(e){if(id===serial)report(e.message)}
  }
  $('useRef').onclick=()=>{if(!$('useRef').disabled)start(+$('useRef').dataset.cm)}
}

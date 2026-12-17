import {sample,printShade} from './surface.js'
// Orthographic software rasterizer. World axes: Y up, Z toward the camera.
function prepare({vertices, faces}, color) {
  const normals=vertices.map(()=>[0,0,0])
  for(const f of faces){
    const [a,b,c]=f.map(i=>vertices[i])
    const [x,y,z]=b.map((v,i)=>v-a[i]), [u,v,w]=c.map((v,i)=>v-a[i])
    const n=[y*w-z*v,z*u-x*w,x*v-y*u]
    for(const i of f) for(let d=0;d<3;d++) normals[i][d]+=n[d]
  }
  for(const n of normals){
    const len=Math.hypot(...n)||1
    for(let i=0;i<3;i++) n[i]/=len
  }
  return {vertices,faces,normals,color}
}

export function viewport(canvas,onPick,onDraw){
  const ctx=canvas.getContext('2d')
  let doc, drawing=false, painting=false, pick, angle=0, tilt=.05, parts=[], drag=null, frame
  function draw(){
    const dpr=Math.min(devicePixelRatio,2)
    const w=canvas.width=Math.max(1,Math.round(canvas.clientWidth*dpr))
    const h=canvas.height=Math.max(1,Math.round(canvas.clientHeight*dpr))
    pick=null
    if(!parts.length)return
    const scale=Math.min(h/1.82,w/1.02)
    const image=ctx.createImageData(w,h),pixels=image.data
    const depths=new Float32Array(w*h).fill(-10)
    const cos=Math.cos(angle),sin=Math.sin(angle),ct=Math.cos(tilt),st=Math.sin(tilt)
    const rotate=([x,y,z])=>{
      const a=z*cos-x*sin
      return [x*cos+z*sin,y*ct-a*st,y*st+a*ct]
    }
    for(const {vertices,faces,normals,color} of parts){
      const projected=vertices.map(([x,y,z],i)=>{
        const [u,v,d]=rotate([x,y-.81,z])
        const [nx,ny,nz]=rotate(normals[i])
        const diffuse=Math.max(0,-.52*nx+.53*ny+.67*nz)
        const spec=Math.max(0,-.26*nx+.28*ny+.924*nz)**20
        return [w/2+scale*u,h/2-scale*v,d,.59+.49*diffuse+.09*spec+.06*nx]
      })
      const isCloth=faces===parts[4].faces
      let hit
      if(isCloth){
        hit=new Int32Array(w*h).fill(-1)
        pick={hit,projected,faces,width:w}
      }
      for(let face=0;face<faces.length;face++){
        const [i,j,k]=faces[face]
        const stripe=isCloth?printShade(doc.cloth,face,doc.print||"plain"):null
        const [a,b,c]=[projected[i],projected[j],projected[k]]
        const dx=b[0]-a[0],dy=b[1]-a[1],ex=c[0]-a[0],ey=c[1]-a[1]
        const det=dx*ey-dy*ex
        if(Math.abs(det)<1e-8)continue
        const l=Math.max(0,Math.ceil(Math.min(a[0],b[0],c[0])))
        const r=Math.min(w-1,Math.floor(Math.max(a[0],b[0],c[0])))
        const top=Math.max(0,Math.ceil(Math.min(a[1],b[1],c[1])))
        const bottom=Math.min(h-1,Math.floor(Math.max(a[1],b[1],c[1])))
        for(let y=top;y<=bottom;y++)for(let x=l;x<=r;x++){
          const s=((x-a[0])*ey-(y-a[1])*ex)/det
          const t=((y-a[1])*dx-(x-a[0])*dy)/det
          const q=1-s-t
          if(s< -1e-7||t< -1e-7||q< -1e-7)continue
          const z=q*a[2]+s*b[2]+t*c[2],p=y*w+x
          if(depths[p]>=z)continue
          depths[p]=z
          if(isCloth)hit[p]=face
          const light=q*a[3]+s*b[3]+t*c[3]
          const ink=stripe?.(q,s,t)?[244,215,146]:color
          pixels[4*p]=ink[0]*light
          pixels[4*p+1]=ink[1]*light
          pixels[4*p+2]=ink[2]*light
          pixels[4*p+3]=255
        }
      }
    }
    ctx.putImageData(image,0,0)
    for(const line of doc.lines||[]){
      let prev=null
      ctx.strokeStyle=line.cut?'#102f33':'#c13c1d'
      ctx.lineCap='round'
      for(const point of line.points){
        const [x,y,z]=sample(doc.cloth,line.panel,point,pick.projected)
        const ix=Math.round(x),iy=Math.round(y)
        if(ix<0||iy<0||ix>=w||iy>=h||depths[iy*w+ix]-z>.008){prev=null;continue}
        ctx.lineWidth=dpr*(1.6+point[2]*4)
        ctx.beginPath()
        ctx.moveTo(...(prev||[x-.1,y]))
        ctx.lineTo(x,y)
        ctx.stroke()
        prev=[x,y]
      }
    }
    canvas.dataset.angle=angle.toFixed(3)
  }
  function schedule(){cancelAnimationFrame(frame);frame=requestAnimationFrame(draw)}
  new ResizeObserver(schedule).observe(canvas)
  canvas.onpointerdown=e=>{
    if(!e.isPrimary||!doc)return
    canvas.setPointerCapture(e.pointerId)
    if(drawing){painting=true;onDraw(hitAt(e),e.pressure,true);return}
    drag=[e.clientX,e.clientY,angle,tilt]
  }
  canvas.onpointermove=e=>{
    if(!e.isPrimary)return
    if(painting){
      const samples=e.getCoalescedEvents?.()
      for(const pt of samples?.length?samples:[e])onDraw(hitAt(pt),pt.pressure,false)
      return
    }
    if(!drag)return
    angle=drag[2]+(e.clientX-drag[0])*.012
    tilt=Math.max(-.25,Math.min(.32,drag[3]+(e.clientY-drag[1])*.004))
    schedule()
  }
  canvas.onpointerup=e=>{
    if(!e.isPrimary)return
    if(painting){painting=false;return}
    if(!pick||!drag||Math.hypot(e.clientX-drag[0],e.clientY-drag[1])>4)return
    onPick(hitAt(e))
  }
  function hitAt(e){
    if(!pick)return null
    const box=canvas.getBoundingClientRect()
    const x=Math.floor((e.clientX-box.x)*canvas.width/box.width)
    const y=Math.floor((e.clientY-box.y)*canvas.height/box.height)
    if(x<0||x>=canvas.width||y<0||y>=canvas.height)return null
    const face=pick.hit[y*pick.width+x]
    if(!(face>=0))return null
    const [a,b,c]=pick.faces[face].map(i=>pick.projected[i])
    const dx=b[0]-a[0],dy=b[1]-a[1],ex=c[0]-a[0],ey=c[1]-a[1]
    const det=dx*ey-dy*ex
    const u=((x-a[0])*ey-(y-a[1])*ex)/det
    const v=((y-a[1])*dx-(x-a[0])*dy)/det
    return {face,weights:[1-u-v,u,v]}
  }
  canvas.onlostpointercapture=()=>{drag=null;painting=false}
  return {
    reset(){angle=0;tilt=.05;draw()},
    setDrawing(enabled){drawing=enabled;canvas.style.cursor=enabled?'crosshair':'grab'},
    lines(lines){if(doc){doc={...doc,lines};schedule()}},
    show(data){
      doc=data
      parts=doc?[
        prepare(doc.avatar,[231,209,183]),prepare(doc.stand,[89,76,61]),
        prepare(doc.cap,[138,98,61]),prepare(doc.band,[30,92,85]),
        prepare(doc.cloth,[43,146,132])
      ]:[]
      draw()
    }
  }
}

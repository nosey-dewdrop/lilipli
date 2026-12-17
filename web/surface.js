// The editable coordinate is a panel plus fractional (column,row), never a face ID.
export function locate(mesh,{face,weights}){
  const n=mesh.columns, col=Math.floor(face/2)%n
  const [panel,[first,last]]=Object.entries(mesh.panels).find(([,r])=>col>=r[0]&&col<r[1])
  let u=0,v=0
  mesh.faces[face].forEach((i,k)=>{
    u+=weights[k]*((i%n-first+n)%n)/(last-first)
    v+=weights[k]*Math.floor(i/n)/mesh.rows
  })
  const clamp=x=>Math.min(1,Math.max(0,x))
  return {panel,point:[clamp(u),clamp(v)]}
}

// Interpolate over the same diagonal used by physics::faces.
export function sample(mesh,panel,[u,v],screen){
  const [first,end]=mesh.panels[panel], n=end-first
  const x=u*n,y=v*mesh.rows
  const col=Math.min(n-1,Math.floor(x)),row=Math.min(mesh.rows-1,Math.floor(y))
  const s=x-col,t=y-row
  const vertex=(i,j)=>screen?screen[(row+j)*mesh.columns+(first+col+i)%mesh.columns]:
    mesh.local_m[(row+j)*(n+1)+col+i]
  const [a,b,c,weights]=s+t<=1?
    [vertex(0,0),vertex(1,0),vertex(0,1),[1-s-t,s,t]]:
    [vertex(1,1),vertex(1,0),vertex(0,1),[s+t-1,1-t,1-s]]
  return a.map((q,i)=>q*weights[0]+b[i]*weights[1]+c[i]*weights[2])
}

export function printShade(mesh,face,mode){
  const n=mesh.columns, col=Math.floor(face/2)%n
  if(mode==='plain'||(mode==='front'&&col>=n/2))return null
  // Arc distance from waist in metres. Both panels have the same stripe phase.
  const width=n/2+1
  const levels=mesh.faces[face].map(i=>{
    const row=Math.floor(i/n)
    const p=mesh.local_m[row*width],a=mesh.local_m[0]
    return Math.hypot(p[0]-a[0],p[1]-a[1])
  })
  return (a,b,c)=>((levels[0]*a+levels[1]*b+levels[2]*c)%0.05)<0.012
}

// Reverse picking in the 2D panel with the same triangulation as the drape.
export function fromPattern(mesh,panel,x,y){
  const n=mesh.columns, [start,end]=mesh.panels[panel]
  for(let row=0;row<mesh.rows;row++)for(let col=start;col<end;col++){
    for(let half=0;half<2;half++){
      const face=2*(row*n+col)+half
      const [a,b,c]=mesh.faces[face].map(i=>mesh.local_m[
        Math.floor(i/n)*(end-start+1)+(i%n-start+n)%n])
      const [dx,dy]=[b[0]-a[0],b[1]-a[1]], [ex,ey]=[c[0]-a[0],c[1]-a[1]]
      const det=dx*ey-dy*ex
      const s=((x-a[0])*ey-(y-a[1])*ex)/det
      const t=((y-a[1])*dx-(x-a[0])*dy)/det
      if(s>=-1e-10&&t>=-1e-10&&s+t<=1+1e-10)return {face,weights:[1-s-t,s,t]}
    }
  }
  return null
}

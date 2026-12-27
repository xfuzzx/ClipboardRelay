"use strict";
// Reads the fixed Version 5-L, mask 0 byte-mode codes produced by the PC.
// Designed for clear screen photos. The native Camera app remains a fallback.
function decodeRelayQR(image) {
  const {width:w, height:h, data} = image;
  const gray = new Uint8Array(w*h), hist = new Uint32Array(256);
  for (let i=0; i<gray.length; i++) {
    const p=i*4, v=(data[p]*77+data[p+1]*150+data[p+2]*29)>>8;
    gray[i]=v; hist[v]++;
  }
  // Otsu threshold accommodates different screen brightness levels.
  let total=0, sum=0, left=0, leftSum=0, best=-1, threshold=127;
  for (let i=0;i<256;i++) {total+=hist[i]; sum+=i*hist[i];}
  for (let i=0;i<255;i++) {
    left+=hist[i]; leftSum+=i*hist[i];
    if (!left || left===total) continue;
    const delta=leftSum/left-(sum-leftSum)/(total-left);
    const score=left*(total-left)*delta*delta;
    if (score>best) {best=score; threshold=i;}
  }
  const black=(x,y) => x>=0 && y>=0 && x<w && y<h && gray[y*w+x]<=threshold;
  const ratio=a => {
    const u=a.reduce((s,v)=>s+v,0)/7;
    return u>=1 && a.every((v,i)=>Math.abs(v-(i===2?3:1)*u)<u*(i===2?1.5:.85));
  };
  function vertical(x,y) {
    let up=y, down=y;
    while (up>=0 && black(x,up)) up--;
    while (down<h && black(x,down)) down++;
    let a=up, b=down;
    while (a>=0 && !black(x,a)) a--;
    while (b<h && !black(x,b)) b++;
    let c=a, d=b;
    while (c>=0 && black(x,c)) c--;
    while (d<h && black(x,d)) d++;
    const runs=[a-c,up-a,down-up-1,b-down,d-b];
    return ratio(runs) ? (up+down)/2 : null;
  }
  const points=[];
  for (let y=0;y<h;y+=2) {
    const runs=[]; let start=0, color=black(0,y);
    for (let x=1;x<=w;x++) {
      const next=x<w && black(x,y);
      if (x<w && next===color) continue;
      runs.push({start, size:x-start, color});
      if (runs.length>=5) {
        const r=runs.slice(-5);
        if (r[0].color && !r[1].color && r[2].color && !r[3].color && r[4].color
            && ratio(r.map(a=>a.size))) {
          const cx=Math.round(r[2].start+r[2].size/2), cy=vertical(cx,y);
          if (cy!==null) {
            const unit=r.reduce((s,a)=>s+a.size,0)/7;
            const p=points.find(p=>Math.hypot(p.x-cx,p.y-cy)<unit*2);
            if (p) {p.x=(p.x*p.n+cx)/(p.n+1); p.y=(p.y*p.n+cy)/(p.n+1); p.n++;}
            else points.push({x:cx,y:cy,n:1,unit});
          }
        }
      }
      start=x; color=next;
    }
  }
  const candidates=points.sort((a,b)=>b.n-a.n).slice(0,12);
  for (const tl of candidates) for (const tr of candidates) for (const bl of candidates) {
    if (tl===tr || tl===bl || tr===bl) continue;
    const ax=tr.x-tl.x, ay=tr.y-tl.y, bx=bl.x-tl.x, by=bl.y-tl.y;
    const al=Math.hypot(ax,ay), blen=Math.hypot(bx,by);
    if (ax*by-ay*bx<=0 || al/blen<.65 || al/blen>1.55 ||
        Math.abs(ax*bx+ay*by)>al*blen*.35 || al/tl.unit<23 || al/tl.unit>38) continue;
    const n=37, matrix=Array.from({length:n},()=>Array(n).fill(false));
    for (let r=0;r<n;r++) for (let c=0;c<n;c++) {
      const u=(c-3)/30, v=(r-3)/30;
      matrix[r][c]=black(Math.round(tl.x+u*ax+v*bx),Math.round(tl.y+u*ay+v*by));
    }
    const reserved=(r,c) => r===6 || c===6 || (r<=8 && c<=8) ||
      (r<=8 && c>=n-8) || (r>=n-8 && c<=8) ||
      (Math.abs(r-30)<=2 && Math.abs(c-30)<=2);
    const bits=[]; let upward=true;
    for (let right=n-1;right>0;right-=2) {
      if (right===6) right--;
      for (let i=0;i<n;i++) {
        const r=upward?n-1-i:i;
        for (let j=0;j<2;j++) {
          const c=right-j;
          if (!reserved(r,c)) bits.push(Number(matrix[r][c] !== ((r+c)%2===0)));
        }
      }
      upward=!upward;
    }
    let pos=0;
    const read=k => {let v=0; for(let i=0;i<k;i++) v=(v<<1)|(bits[pos++]||0); return v;};
    if (read(4)!==4) continue;
    const length=read(8);
    if (length<15 || length>106) continue;
    const bytes=Uint8Array.from({length},()=>read(8));
    const value=new TextDecoder().decode(bytes);
    if (/^https?:\/\/[^\s]+\/#pin=\d{8}$/.test(value)) return value;
  }
  return null;
}

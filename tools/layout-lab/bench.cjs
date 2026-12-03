/* Developer-only: compare orthogonal centerlines, never load the encrypted tree. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {performance} = require('node:perf_hooks');
const ELK = require('elkjs/lib/elk.bundled.js');
const elk = new ELK();
const root = path.resolve(process.env.FAMILY_TREE_REPO || path.join(__dirname, '../..'));
const W=162, H=150;

// Public inputs are fixed by design; no general-purpose input-file flag.
const pub = JSON.parse(execFileSync('python3',['-B','-c',`
from pathlib import Path
import sys,json
sys.path.insert(0,'scripts'); import render
d=render.build_data(render.parse(Path('data/public.ged').read_text(encoding='utf-8')),public=True,bookmarks=json.loads(Path('data/public-ids.json').read_text(encoding='utf-8')))
print(json.dumps({'home':d['home'],'people':{k:{i:p[i] for i in ('name','asParent','asChild')} for k,p in d['people'].items()},'families':{k:{i:f[i] for i in ('partners','children','status')} for k,f in d['families'].items()}}))`],{cwd:root,encoding:'utf8'}));
const template = fs.readFileSync(path.join(root,'scripts/tree.html'),'utf8');
const start=template.indexOf('function familyBoard('), stop=template.indexOf('const svgNS=',start);
assert.ok(start>=0&&stop>start,'locate the production layout function');
const getBoard = new Function('people','families','homePerson','groups', template.slice(start,stop)+'\nreturn familyBoard();');
function groupsOf(m){
  const sorted=Object.keys(m.people).sort((a,b)=>m.people[a].name.localeCompare(m.people[b].name,'ru'));
  const groups=[],seen=new Set();
  for(const id of sorted){if(seen.has(id))continue;const group=[],stack=[id];groups.push(group);
    while(stack.length){const p=stack.pop();if(seen.has(p))continue;seen.add(p);group.push(p);
      for(const f of [...m.people[p].asChild,...m.people[p].asParent])stack.push(...m.families[f].partners,...m.families[f].children);
    }}return groups;
}
function synthetic(){
  const m={home:'p0',people:{},families:{}};let i=0, j=0;
  function person(){const id='p'+i++;m.people[id]={name:id,asParent:[],asChild:[]};return id;}
  function family(partners,children){const id='f'+j++;m.families[id]={partners,children,status:'confirmed'};
    for(const p of partners)m.people[p].asParent.push(id);for(const p of children)m.people[p].asChild.push(id);}
  let frontier=[person()];
  for(let gen=0;gen<5;gen++){let next=[],previousPartner;
    for(const [k,p] of frontier.entries()){
      // Some people have two families; some sibling branches interconnect.
      const partner=k%17===2?previousPartner:person(),kids=[person(),person(),person()];
      family([p,partner],kids);if(k>0&&k%23===0)family([p], [next.at(-1)]);
      next.push(...kids);previousPartner=partner;
    }frontier=next;
  }return m;
}
function board(m){
  const b=getBoard(m.people,m.families,m.home,groupsOf(m));
  return {nodes:b.nodes.map(p=>({id:p.id,x:p.x-W/2,y:p.y,width:W,height:H})),
    edges:b.edges.flatMap(e=>e.runs.map(points=>({fid:e.fid,points}))),
    arrows:b.edges.flatMap(e=>e.arrows.map(a=>[e.fid,a.child])), joints:b.edges.filter(e=>e.joint).map(e=>[e.joint.x,e.joint.y])};
}
// Give each family its own real vertex, including one-/zero-parent families.
// ELK places and routes these vertices; it does not infer a partner rank constraint.
async function layered(m){
  const children=[],edges=[],edgeInfo=new Map();
  function addNode(id,w,h,top,bottom){children.push({id,width:w,height:h,layoutOptions:{'elk.portConstraints':'FIXED_SIDE'},
    ports:[...top.map(key=>[key,'NORTH']),...bottom.map(key=>[key,'SOUTH'])].map(([key,side])=>({id:key,width:0,height:0,layoutOptions:{'elk.port.side':side}}))});}
  function edge(fid,from,to,child){const id='e'+edges.length;edges.push({id,sources:[from],targets:[to]});edgeInfo.set(id,{fid,child});}
  for(const [p,v] of Object.entries(m.people))addNode(p,W,H,v.asChild.map(f=>`child:${p}:${f}`),v.asParent.map(f=>`parent:${p}:${f}`));
  for(const [fid,f] of Object.entries(m.families)){
    addNode(fid,6,6,f.partners.map(p=>`in:${fid}:${p}`),f.children.map(p=>`out:${fid}:${p}`));
    for(const p of f.partners)edge(fid,`parent:${p}:${fid}`,`in:${fid}:${p}`);
    for(const p of f.children)edge(fid,`out:${fid}:${p}`,`child:${p}:${fid}`,p);
  }
  const res=await elk.layout({id:'graph',layoutOptions:{'elk.algorithm':'layered','elk.direction':'DOWN','elk.edgeRouting':'ORTHOGONAL',
    'elk.spacing.nodeNode':'22','elk.layered.spacing.nodeNodeBetweenLayers':'40','elk.randomSeed':'1'},children,edges});
  const ps=new Map(res.children.map(n=>[n.id,n]));const arrows=[];
  const runs=res.edges.flatMap(e=>{const {fid,child}=edgeInfo.get(e.id);assert.equal(e.sections.length,1);
    const s=e.sections[0];if(child){const n=ps.get(child);assert.ok(Math.abs(s.endPoint.y-n.y)<.01&&s.endPoint.x>=n.x&&s.endPoint.x<=n.x+n.width,'edge ends at the child top');arrows.push([fid,child]);}
    return [{fid,points:[s.startPoint,...(s.bendPoints||[]),s.endPoint].map(p=>[p.x,p.y].map(v=>Math.round(v*1000000)/1000000))}];});
  return {nodes:res.children.filter(n=>m.people[n.id]),edges:runs,arrows,joints:res.children.filter(n=>m.families[n.id]).map(n=>[n.x+n.width/2,n.y+n.height/2])};
}
function analyze(m,b){
  const proper=(a,x,z)=>Math.min(a,z)<x&&x<Math.max(a,z),crossings=new Set(),hits=new Set();
  const hs=[],vs=[];
  for(const {fid,points} of b.edges)for(let k=1;k<points.length;k++){
    const [x,y]=points[k-1],[u,v]=points[k];assert.ok(x===u||y===v,JSON.stringify([fid,x,y,u,v]));
    if(x===u&&y===v)continue;
    (y===v?hs:vs).push({fid,base:y===v?y:x,lo:y===v?Math.min(x,u):Math.min(y,v),hi:y===v?Math.max(x,u):Math.max(y,v)});
  }
  for(const a of hs)for(const d of vs){if(a.fid===d.fid||!proper(a.lo,d.base,a.hi)||!proper(d.lo,a.base,d.hi))continue;
    crossings.add([...[a.fid,d.fid].sort(),d.base,a.base].join('/'));}
  let nodeOverlaps=0;for(const [i,n] of b.nodes.entries())for(const o of b.nodes.slice(i+1))if(Math.min(n.x+n.width,o.x+o.width)>Math.max(n.x,o.x)&&Math.min(n.y+n.height,o.y+o.height)>Math.max(n.y,o.y))nodeOverlaps++;
  // Count unrelated routes intersecting a conservative card envelope only; own-family lines to avatar sides are intentional.
  const excludes=new Map(Object.entries(m.families).map(([id,f])=>[id,new Set([...f.partners,...f.children])]));
  for(const [segs,hor] of [[hs,true],[vs,false]])for(const s of segs)for(const n of b.nodes){
    if(excludes.get(s.fid).has(n.id))continue;
    const a=hor?n.x:n.y, q=hor?n.width:n.height, other=hor?n.y:n.x, h=hor?n.height:n.width;
    if(proper(other,s.base,other+h)&&Math.min(s.hi,a+q)>Math.max(s.lo,a))hits.add(`${s.fid}/${n.id}`);
  }
  const ns=new Map(b.nodes.map(n=>[n.id,n])); assert.equal(ns.size,Object.keys(m.people).length);
  const sortedKeys=arr=>arr.map(x=>JSON.stringify(x)).sort();
  assert.deepEqual(sortedKeys(b.arrows),sortedKeys(Object.entries(m.families).flatMap(([f,v])=>v.children.map(p=>[f,p]))));
  const couples=Object.values(m.families).filter(f=>f.partners.length>=2);
  const split=couples.filter(f=>new Set(f.partners.map(id=>ns.get(id).y)).size>1).length;
  const far=couples.filter(f=>{const ps=f.partners.map(p=>ns.get(p));if(new Set(ps.map(p=>p.y)).size>1)return false;
    const xs=ps.map(p=>p.x);return b.nodes.some(n=>!f.partners.includes(n.id)&&n.y===ps[0].y&&proper(Math.min(...xs),n.x,Math.max(...xs)));}).length;
  return {persons:ns.size,families:Object.keys(m.families).length,childTips:b.arrows.length,crossings:crossings.size,
    cardOverlaps:nodeOverlaps,foreignCardHits:hits.size,splitPartnerRows:split,nonadjacentSameRowCouples:far,twoPlusPartners:couples.length};
}
function saveSvg(file,b){ // IDs only. Different family colors are diagnostic, not evidence labels.
  const points=[...b.nodes.flatMap(n=>[[n.x,n.y],[n.x+n.width,n.y+n.height]]),...b.edges.flatMap(e=>e.points)];
  const xx=points.map(p=>p[0]),yy=points.map(p=>p[1]),x=Math.min(...xx)-8,y=Math.min(...yy)-8;
  const line=(e)=>`<polyline fill="none" stroke="hsl(${(parseInt(e.fid.slice(1),10)*47)%360} 45% 45%)" stroke-width="2" points="${e.points.map(p=>p.join(',')).join(' ')}"/>`;
  const parts=b.nodes.map(n=>`<rect x="${n.x}" y="${n.y}" width="${n.width}" height="${n.height}" fill="#789" fill-opacity=".12" stroke="#9ab"/><text x="${n.x+6}" y="${n.y+25}">${/^p\d+$/.test(n.id)?n.id:''}</text>`);
  fs.writeFileSync(file,`<svg xmlns="http://www.w3.org/2000/svg" viewBox="${x} ${y} ${Math.ceil(Math.max(...xx)-x+8)} ${Math.ceil(Math.max(...yy)-y+8)}">\n${parts.join('\n')}\n${b.edges.map(line).join('\n')}\n${b.joints.map(([x,y])=>`<circle cx="${x}" cy="${y}" r="3"/>`).join('\n')}\n</svg>\n`);
}
(async()=>{for(const [dataset,m] of [['public',pub],['synthetic',synthetic()]])for(const [engine,fn] of [['board',board],['elk',layered]]){
  const start=performance.now(),b=await fn(m),elapsedMs=Math.round(performance.now()-start);
  console.log(JSON.stringify({dataset,engine,...analyze(m,b),elapsedMs}));
  if(process.env.LAYOUT_SVG_DIR)saveSvg(path.join(process.env.LAYOUT_SVG_DIR,`${dataset}-${engine}.svg`),b);
}})().catch(e=>{console.error(e);process.exitCode=1;});

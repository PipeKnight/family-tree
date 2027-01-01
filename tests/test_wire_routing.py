"""Regressions for visually misleading lines in the complete family board."""
from pathlib import Path
import json
import shutil
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import render


@unittest.skipUnless(shutil.which("node"), "Node required for board geometry")
class WireRoutingTests(unittest.TestCase):
    def test_public_parents_and_busy_channels(self):
        template = render.TEMPLATE.read_text(encoding="utf-8")
        layout = template[template.index("function familyBoard("):template.index("const svgNS=")]
        public = render.build_data(
            render.parse((ROOT / "data/public.ged").read_text(encoding="utf-8")), public=True,
            bookmarks=json.loads((ROOT / "data/public-ids.json").read_text(encoding="utf-8")))
        script = r"""
const assert=require("node:assert/strict"); let {people,families,home:homePerson}=MODEL,groups;
LAYOUT
function build(){
  groups=[];const todo=new Set(Object.keys(people));
  while(todo.size){const stack=[todo.values().next().value],g=[];
    while(stack.length){let id=stack.pop();if(!todo.delete(id))continue;g.push(id);
      for(const f of [...people[id].asChild,...people[id].asParent])
        stack.push(...families[f].partners,...families[f].children);
    }groups.push(g);
  }
  return familyBoard();
}
const d=build(),edgeFor=child=>d.edges.find(e=>e.fid===people[child].asChild[0]);
const bitki=d.edges.find(e=>families[e.fid]?.householdChildren?.includes("p44"));
assert.equal(families[bitki.fid].status,"confirmed");
assert.deepEqual(bitki.arrows.filter(a=>a.status==="hypothesis").map(a=>a.child),["p44"]);
assert.equal(bitki.tentativePaths.length,1);
const lyuda=bitki.arrows.find(a=>a.child==="p44");
assert(bitki.tentativePaths[0].endsWith(" L"+[lyuda.x,lyuda.y]));
assert(!bitki.paths.some(p=>p.endsWith(" L"+[lyuda.x,lyuda.y])));
const maternal=edgeFor("p52"),paternal=edgeFor("p53");
assert.deepEqual(new Set(families[maternal.fid].partners),new Set(["p48","p49"]));
assert.deepEqual(new Set(families[paternal.fid].partners),new Set(["p50","p51"]));
const segments=e=>e.runs.flatMap(a=>a.slice(1).map((b,i)=>[a[i],b]));
for(const [e,child,other] of [[maternal,"p52","p53"],[paternal,"p53","p52"]]){
  const target=d.position.get(child), wrong=d.position.get(other);
  assert.deepEqual(e.arrows,[{x:target.x,y:target.y-6,child}]);
  if(e.joint.x===target.x){
    assert(segments(e).some(([[x,y],[u,v]])=>x===target.x&&u===x&&
      Math.min(y,v)===e.joint.y&&Math.max(y,v)===target.y-6),
      "an aligned parent and child have an uninterrupted straight stem");
  }else{
    assert(e.paths.some(p=>p.includes(" Q")),"readable rounded turns when the child is offset");
  }
  assert(Math.abs(e.joint.x-wrong.x)>=8,"a grandparent trunk must not continue down another parent's column");
  const wires=segments(e);
  assert(!wires.some(([[x,y],[u,v]])=>x===u&&x===wrong.x&&Math.max(y,v)>=wrong.y-18),
    "a foreign wire touched the wrong child's entry");
  assert(wires.some(([[x,y],[u,v]])=>x===u&&x===target.x&&Math.max(y,v)===target.y-6));
}
const rail=e=>segments(e).find(([[x,y],[u,v]])=>y===v&&y>e.joint.y)?.[0][1];
const mRail=rail(maternal),pRail=rail(paternal);
if(mRail!==undefined&&pRail!==undefined)
  assert.notEqual(mRail,pRail,"unrelated families may not share a bus track");
const bridge=d.edges.find(e=>e.siblingsOnly&&families[e.fid]?.children.includes("p1091"));
assert(bridge&&bridge.paths.length,"hypothetical sibling bridge must be drawn on the board");
assert.equal(bridge.status,"hypothesis");
assert.deepEqual(new Set(families[bridge.fid].children),new Set(["p387","p1091"]));
assert.deepEqual(families[bridge.fid].partners,[]);
assert.deepEqual(bridge.arrows,[]);
assert.equal(d.position.get("p94").region,d.position.get("p51").region);
const rel=require("./scripts/relationship.js"), adjacency=rel.graph(people,families);
for(const [a,b,name] of [["p30","p126","двоюродный брат"],["p94","p51","четвероюродный брат"]]){
  const paths=rel.find(adjacency,a,b).groups;
  assert(paths.length&&!paths.some(g=>g.confirmed),"the bridge must never pass as confirmed");
  assert(paths.some(g=>g.paths.some(p=>p.some(e=>e.kind==="sib"&&e.status==="hypothesis")&&
    rel.label(people,p)===name)));
}
for(const e of d.edges){
  for(const a of e.arrows)assert(Math.abs(a.x-d.position.get(a.child).x)<=18);
  if(e.siblingsOnly){assert.equal(e.arrows.length,0);assert.equal(e.joint,null);}
}
for(const [fid,f] of Object.entries(families)){
  if(!f.partners.length)continue;
  const matching=d.edges.filter(e=>e.fid===fid||(!f.distinctParentage&&f.status==="confirmed"&&
    f.partners.length===2&&families[e.fid]&&!families[e.fid].distinctParentage&&families[e.fid].status===f.status&&
    families[e.fid].partners.length===2&&f.partners.every(p=>families[e.fid].partners.includes(p))));
  assert.equal(matching.length,1,"each confirmed parent pair must use one wire group");
  for(const c of f.children)assert(matching[0].arrows.some(a=>a.child===c)||
    d.edges.some(e=>e.sourceFamily===fid&&e.scopeChildren.includes(c)&&e.sharedParent===f.partners[0]));
}
// Two archival sources, one confirmed couple. Preserve the underlying
// records; their child routes must share one trunk and not double up.
{
  people={};families={};homePerson="c1";
  function person(id){return people[id]??={sex:"",asParent:[],asChild:[]};}
  function fam(fid,partners,children,status,distinctParentage=false){
    families[fid]={partners,children,status,distinctParentage};
    partners.forEach(p=>person(p).asParent.push(fid));
    children.forEach(c=>person(c).asChild.push(fid));
  }
  fam("f1",["p","q"],["c1","c2"],"confirmed");
  fam("f2",["q","p"],["c2","c3"],"confirmed");
  fam("f3",[],["c2","c3"],"hypothesis");  // Redundant only on the board.
  fam("f4",[],["c1","c4"],"hypothesis");  // Unresolved sibling candidate.
  fam("f5",["q","p"],["c5"],"confirmed",true); // E.g. adoption.
  const snapshot=JSON.stringify(families),d=build();
  assert.equal(JSON.stringify(families),snapshot);
  assert.deepEqual(d.edges.map(e=>e.fid),["f1","f4","f5"]);
  const [unified,siblings,otherParentage]=d.edges;
  assert(unified.joint);
  assert.deepEqual(unified.arrows.map(a=>a.child),["c1","c2","c3"]);
  assert.deepEqual(otherParentage.arrows.map(a=>a.child),["c5"]);
  assert.deepEqual(siblings.arrows,[]);assert.equal(siblings.joint,null);
  assert(siblings.siblingsOnly);
  for(const c of ["c1","c4"]){
    const {x,y}=d.position.get(c);
    assert(segments(siblings).some(([[a,b],[u,v]])=>a===x+25&&b===v&&u>a&&b>y),
      "a sibling-only link touches the side of the card, not the top");
  }
}
// A single documented origin alongside one couple yields a lateral link
// through the shared parent, never a new arrow implying the spouse.
{
  people={};families={};homePerson="coupleChild";
  function person(id){return people[id]??={sex:"",asParent:[],asChild:[]};}
  function fam(fid,partners,children,status,otherParentScope){
    families[fid]={partners,children,status,otherParentScope};
    partners.forEach(p=>person(p).asParent.push(fid));
    children.forEach(c=>person(c).asChild.push(fid));
  }
  fam("f1",["p","q"],["coupleChild"],"hypothesis");
  fam("f2",["p"],["unknown","mixed"],"confirmed","UNKNOWN");
  fam("f3",["r"],["mixed"],"hypothesis");
  fam("f4",["p"],["distinct"],"confirmed","DISTINCT_UNION");
  const original=JSON.stringify(families),d=build();
  const byID=id=>d.edges.find(e=>e.fid===id);
  assert.deepEqual(byID("f1").arrows.map(a=>a.child),["coupleChild"]);
  assert.deepEqual(byID("f2").arrows.map(a=>a.child),["mixed"]);
  assert.deepEqual(byID("f3").arrows.map(a=>a.child),["mixed"]);
  assert.deepEqual(byID("f4").arrows.map(a=>a.child),["distinct"]);
  const side=byID("f2:shared");
  assert(side.siblingsOnly);assert.equal(side.sharedParent,"p");
  assert.equal(side.status,"hypothesis","proof of one link cannot upgrade the other");
  assert.deepEqual(side.scopeChildren,["unknown"]);assert.deepEqual(side.arrows,[]);
  assert.equal(side.joint,null);assert.equal(JSON.stringify(families),original);
  // Where two partner-bearing records exist there is no safe visual grouping
  // with either couple, so keep the independent, qualified line.
  fam("f5",["p","z"],["otherUnionChild"],"confirmed");
  const many=build();
  assert(many.edges.every(e=>!e.sharedParent));
  assert.deepEqual(many.edges.find(e=>e.fid==="f2").arrows.map(a=>a.child),["unknown","mixed"]);
}
// An existing confirmed sibling rail is stronger than an optional lateral
// presentation of candidate parentage. Keep the candidate's direct origin.
{
  people={};families={};homePerson="documented";
  function person(id){return people[id]??={sex:"",asParent:[],asChild:[]};}
  function fam(fid,partners,children,status,otherParentScope){
    families[fid]={partners,children,status,otherParentScope};
    partners.forEach(p=>person(p).asParent.push(fid));
    children.forEach(c=>person(c).asChild.push(fid));
  }
  fam("f1",["p","q"],["documented"],"confirmed");
  fam("f2",["p"],["candidate"],"hypothesis","UNKNOWN");
  fam("f3",[],["candidate","documented"],"confirmed");
  const original=JSON.stringify(families),d=build();
  const byID=id=>d.edges.find(e=>e.fid===id);
  assert.deepEqual(byID("f2").arrows.map(a=>a.child),["candidate"]);
  assert(!byID("f2").sharedParent);
  assert(byID("f3").siblingsOnly);
  assert.equal(d.edges.filter(e=>e.siblingsOnly).length,1);
  assert.equal(JSON.stringify(families),original);
}
// Two separate, differently evidenced parent records should be easy to read
// without fabricating a union. A synthetic fixture keeps the regression
// independent of future discoveries concerning Ivan Merinov and his mother.
{
  const c="qq",dad="a1",mum="a2",other="m";
  people={};families={};homePerson=c;
  function person(id){return people[id]??={sex:"",asParent:[],asChild:[]};}
  function fam(fid,parent,children,status){
    families[fid]={partners:[parent],children,status};
    person(parent).asParent.push(fid);children.forEach(child=>person(child).asChild.push(fid));
  }
  fam("fa",dad,[c,"l"],"confirmed");fam("fb",mum,[c,"r"],"hypothesis");fam("fc",other,["l","r"],"confirmed");
  person(dad).sex="M";person(mum).sex="F";
  const separate=JSON.stringify(families),mixed=build(),target=mixed.position.get(c);
  const a=mixed.position.get(dad),b=mixed.position.get(mum);
  assert.equal(a.row,b.row);
  const between=(d,x,y)=>d.nodes.filter(n=>n.region===x.region&&n.row===x.row&&n.x>Math.min(x.x,y.x)&&n.x<Math.max(x.x,y.x));
  assert.equal(between(mixed,a,b).length,0,"split parents should occupy neighbouring slots");
  const tips=[];
  for(const [fid,status] of [["fa","confirmed"],["fb","hypothesis"]]){
    const e=mixed.edges.find(edge=>edge.fid===fid);
    assert.equal(families[e.fid].status,status);
    assert.equal(e.joint,null,"independent parent records must not acquire a union junction");
    const tip=e.arrows.find(a=>a.child===c);
    assert(tip);assert.equal(tip.y,target.y-6);tips.push(tip.x);
    assert(!e.arrows.some(a=>a.child===dad||a.child===mum));
  }
  assert.notEqual(tips[0],tips[1],"each independent wire has its own port at the child");
  assert.equal(JSON.stringify(families),separate);
  assert.equal(mixed.edges.length,3);assert.equal(mixed.nodes.length,6);
  // Competing candidates for the same role, or unknown roles, stay in
  // their ordinary barycentric slots instead of being paired automatically.
  for(const sex of ["M",""]){
    person(mum).sex=sex;const d=build();
    assert.deepEqual(between(d,d.position.get(dad),d.position.get(mum)).map(n=>n.id),[other]);
  }
}
// More than five competing families, a common child with several possible
// parental links, and mixed link evidence. No modulo-wrapped lanes or ports.
people={};families={};homePerson="shared";
const add=id=>people[id]??={asParent:[],asChild:[]};
for(let i=0;i<8;i++){
  const id="f"+i,partners=["a"+i,"b"+i],children=["shared","c"+i];
  families[id]={partners,children,status:["confirmed","hypothesis","unverified"][i%3]};
  for(const p of partners)add(p).asParent.push(id);
  for(const c of children)add(c).asChild.push(id);
}
const busy=build(), ys=[],xs=[];
for(const e of busy.edges){
  const px=e.arrows.find(a=>a.child==="shared").x;
  xs.push(px);const h=segments(e).find(([[x,y],[u,v]])=>y===v&&y>e.joint.y);
  assert(h);ys.push(h[0][1]);
}
assert.equal(new Set(ys).size,8);assert.equal(new Set(xs).size,8);
"""
        subprocess.run(["node", "-"], input=script.replace("MODEL", json.dumps(public)).replace("LAYOUT", layout),
                       text=True, check=True)

    def test_clearance_is_painted_below_each_familys_evidence_stroke(self):
        page = render.TEMPLATE.read_text(encoding="utf-8")
        graph = page[page.index("function graph()"):page.index("function boardSelection()")]
        self.assertIn('g.append(svg("path",{d:tentative?d+" "+tentative:d,"class":"wire-clearance"}),svg("path",{d,"class":"wire "+status}))', graph)
        self.assertIn(".wire.hypothesis", page)
        self.assertIn("stroke-dasharray:", page)
        self.assertIn(".wire.confirmed", page)
        self.assertIn("e.junctions", graph)

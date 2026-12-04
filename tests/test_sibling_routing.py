"""Geometry of a sibling bracket versus a marriage and a parent arrow."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import render


@unittest.skipUnless(shutil.which("node"), "Node required for board geometry")
class SiblingRoutingTests(unittest.TestCase):
    def test_adjacent_chips_and_fallback_rails(self):
        template = (ROOT / "scripts/tree.html").read_text(encoding="utf-8")
        layout = template[template.index("function familyBoard("):template.index("const svgNS=")]
        public = render.build_data(
            render.parse((ROOT / "data/public.ged").read_text(encoding="utf-8")), public=True,
            bookmarks=json.loads((ROOT / "data/public-ids.json").read_text(encoding="utf-8")))
        js = r"""
const assert=require("node:assert/strict"); let {people,families,home:homePerson}=MODEL,groups;
LAYOUT
function build(){
  groups=[];const todo=new Set(Object.keys(people));
  while(todo.size){const stack=[todo.values().next().value],g=[];
    while(stack.length){const p=stack.pop();if(!todo.delete(p))continue;g.push(p);
      for(const id of [...people[p].asParent,...people[p].asChild])stack.push(...families[id].partners,...families[id].children);
    }groups.push(g);
  }
  return familyBoard();
}
const runs=e=>e.runs.flat();
function checkBracket(d,e,ids){
  const [l,r]=ids.map(p=>d.position.get(p)).sort((a,b)=>a.x-b.x);
  assert.equal(l.row,r.row);assert(e.siblingsOnly);assert.equal(e.joint,null);assert.deepEqual(e.arrows,[]);
  assert.equal(e.runs.length,1,"a single continuous bracket, not two endpoints and a remote bus");
  const points=runs(e);assert.equal(points[0][0],l.x+25);assert.equal(points.at(-1)[0],r.x-25);
  assert.equal(points[0][1],points.at(-1)[1]);assert(points.every(([x,y])=>x>l.x&&x<r.x&&y>=l.y&&y<l.y+53),
    "stay at chip height; do not make a U-turn down through name labels");
  const ys=points.map(p=>p[1]);assert(Math.max(...ys)-Math.min(...ys)>=6,"a bracket, not a straight marriage line");
}
function fixture(home,records){
  people={};families={};homePerson=home;
  const person=id=>people[id]??={sex:"",asParent:[],asChild:[]};
  for(const [fid,partners,children,status,otherParentScope] of records){
    families[fid]={partners,children,status,otherParentScope};
    for(const id of partners)person(id).asParent.push(fid);for(const id of children)person(id).asChild.push(fid);
  }
  const input=JSON.stringify(families),d=build();assert.equal(JSON.stringify(families),input);return d;
}
// Published regression when the lateral projection is still applicable. The
// synthetic twin below continues to exercise it after new evidence is added.
{
  const d=build(),e=d.edges.find(e=>e.sharedParent==="p28"&&e.scopeChildren.includes("p39"));
  if(e&&Math.abs(d.position.get("p164").x-d.position.get("p39").x)===184 &&
     families[e.sourceFamily].children.includes("p39") &&
     Object.values(families).some(f=>f.partners.includes("p28")&&f.children.includes("p164"))){
    checkBracket(d,e,["p39","p164"]);
  }
}
{
  const d=fixture("left",[
    ["pair",["a","b"],["left"],"hypothesis"],
    ["solo",["a"],["right"],"confirmed","UNKNOWN"],
  ]),e=d.edges.find(e=>e.fid==="solo");
  assert.equal(e.sharedParent,"a");assert.equal(e.status,"hypothesis");checkBracket(d,e,["left","right"]);
}
{
  const d=fixture("a",[["siblings",[],["a","b"],"confirmed"]]);
  checkBracket(d,d.edges[0],["a","b"]);
}
// An intervening card (including its text) must remain clear.
{
  const d=fixture("a",[["parent",["p"],["a","b","c"],"confirmed"],["siblings",[],["a","c"],"hypothesis"]]),
    e=d.edges.find(e=>e.fid==="siblings"),m=d.position.get("b");
  assert(d.position.get("a").x<m.x&&m.x<d.position.get("c").x);
  assert(e.siblingsOnly);assert.equal(e.arrows.length,0);
  assert(runs(e).some(([,y])=>y>=m.y+160));
  for(const path of e.runs)for(let i=1;i<path.length;i++){
    const [x,y]=path[i-1],[u,v]=path[i];
    assert(Math.max(x,u)<m.x-81||Math.min(x,u)>m.x+81||Math.max(y,v)<m.y||Math.min(y,v)>=m.y+160);
  }
}
// An existing spouse line in the same gap keeps exclusive use of that gap.
{
  const d=fixture("a",[["couple",["a","b"],[],"confirmed"],["siblings",[],["a","b"],"hypothesis"]]);
  const e=d.edges.find(e=>e.fid==="siblings");
  assert(e.siblingsOnly);assert(runs(e).some(([,y])=>y>=d.position.get("a").y+160));
}
"""
        subprocess.run(["node", "-"], input=js.replace("MODEL", json.dumps(public)).replace("LAYOUT", layout),
                       text=True, check=True)

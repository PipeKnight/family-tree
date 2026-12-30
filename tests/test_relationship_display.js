"use strict";
const test=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs"),path=require("node:path"),vm=require("node:vm");
const {execFileSync}=require("node:child_process");
const {graph,find,displayRoutes}=require("../scripts/relationship.js");
const root=path.resolve(__dirname,".."), source=fs.readFileSync(path.join(root,"scripts/relationship.js"),"utf8");

class Node {
  constructor(tag){this.tagName=tag;this.textContent="";this.className="";this.children=[];this.open=false;}
  setAttribute(){} removeAttribute(){} addEventListener(){}
  append(...children){this.children.push(...children);}
  replaceChildren(...children){this.children=children;}
}
function below(node,tag){
  if(typeof node==="string")return [];
  return [...(node.tagName===tag?[node]:[]),...node.children.flatMap(n=>below(n,tag))];
}
function view(people,families,a,b){
  const env={document:{createElement:t=>new Node(t)}};
  vm.runInNewContext(source,env);
  const panel=new Node("div");
  env.mountRelationship(panel,people,families,{personURL:id=>"/tree/#"+id,publicMeta:()=>"",onChange(){}}).set(a,b);
  return panel.children.at(-1);
}
function family(partners,children,status="confirmed"){return {partners,children,status,marriageRecorded:false};}
function peopleFor(fs){
  const ids=new Set(fs.flatMap(f=>[...f.partners,...f.children]));
  return Object.fromEntries([...ids].map(id=>[id,{name:id,sex:"M",aliases:[],maidenNames:[],romanized:[],birth:{},death:{}}]));
}
const routeIDs=ol=>below(ol,"a").map(n=>n.href.split("#")[1]);

test("one visible explanation; all four routes between families survive a single disclosure",()=>{
  // Four combinations of two parental pairs, joined by two co-parents and their child.
  const fs=[family(["x1","x2"],["a","parent1"]),family(["parent1","parent2"],["child"]),
    family(["y1","y2"],["parent2","b"],"hypothesis")],people=peopleFor(fs);
  const out=view(people,fs,"a","b");
  assert.deepEqual(out.children.map(n=>n.tagName),["section","details"]);
  const [main,more]=out.children;
  assert.equal(below(main,"h3")[0].textContent,"Связь через семейные ветви");
  assert.equal(below(main,"h4")[0].textContent,"Как нашли связь");
  const primary=below(main,"ol");assert.equal(primary.length,1);
  assert.equal(below(main,"details").length,0);
  assert.equal(more.open,false);
  assert.equal(below(more,"summary").length,1);
  assert.equal(more.children[0].textContent,"Альтернативные цепочки (3)");
  const all=[...primary,...below(more,"ol")];
  const signatures=all.map(ol=>JSON.stringify(routeIDs(ol)));
  assert.equal(new Set(signatures).size,4);
  assert(all.every(ol=>routeIDs(ol)[0]==="a"&&routeIDs(ol).at(-1)==="b"));
  assert.equal(below(out,"span").filter(n=>n.className==="badge hypothesis").length,4);
  assert.equal(below(main,"p").filter(p=>p.className==="rel-role-label").length,0);
  const swapped=view(people,fs,"b","a");
  assert.deepEqual(routeIDs(below(swapped.children[0],"ol")[0]).reverse(),routeIDs(primary[0]));
});

test("primary evidence comes first, named roles remain directional, two alternatives share one disclosure",()=>{
  const fs=[family(["ga","gb"],["pa","pb"]),family(["pa"],["a"]),family(["pb"],["b"]),
    family(["new"],["a","b"],"hypothesis")], people=peopleFor(fs);
  people.b.sex="F";
  const [main,details]=view(people,fs,"a","b").children;
  assert.equal(main.children[0].className,"badge confirmed");
  assert.deepEqual(main.children[1].children.map(c=>c.children[1].textContent),["двоюродный брат","двоюродная сестра"]);
  assert.equal(below(main,"ol").length,1);
  assert.equal(details.open,false);
  assert.equal(below(details,"details").length,1);
  assert.equal(below(details,"ol").length,2);
  assert.deepEqual(below(details,"span").filter(n=>n.className.startsWith("badge")).map(n=>n.className),["badge confirmed","badge hypothesis"]);
  assert(below(details,"p").some(n=>n.textContent==="сестра по отцу"));
});

test("identical person/role paths count once, retaining the stronger evidence",()=>{
  const weak=[{from:"a",to:"b",kind:"up",status:"hypothesis"}];
  const strong=[{...weak[0],status:"confirmed"}];
  const people={a:{},b:{}}, groups=[{paths:[weak,weak]},{paths:[strong]}];
  const paths=displayRoutes(people,groups);
  assert.equal(paths.length,1);
  assert.equal(paths[0].path[0].status,"confirmed");
});

test("one tentative common father is named without claiming a different mother",()=>{
  const fs=[family(["safron"],["ivan","vasily"],"hypothesis")],people=peopleFor(fs);
  const output=view(people,fs,"ivan","vasily"), [main]=output.children;
  assert.equal(main.children[0].className,"badge hypothesis");
  assert.deepEqual(main.children[1].children.map(c=>c.children[1].textContent),
    ["брат по отцу","брат по отцу"]);
  assert.deepEqual(routeIDs(below(main,"ol")[0]),["ivan","safron","vasily"]);
  const both=[family(["safron","mother"],["ivan","vasily"],"hypothesis")];
  const [whole]=view(peopleFor(both),both,"ivan","vasily").children;
  assert.deepEqual(whole.children[1].children.map(c=>c.children[1].textContent),["брат","брат"]);
});

test("public URLs reflect current links and show only one expanded route when connected",()=>{
  const peopleAndFamilies=JSON.parse(execFileSync(process.env.PYTHON||"python3",["-B","-c",
    'from pathlib import Path; import json; from scripts.render import build_data, parse; '+
    'p=Path("data/public.ged"); b=json.loads(p.with_name("public-ids.json").read_text(encoding="utf-8")); '+
    'print(json.dumps(build_data(parse(p.read_text(encoding="utf-8-sig")),public=True,bookmarks=b)))'],
    {cwd:root,encoding:"utf8",maxBuffer:16*1024*1024}));
  const {people,families}=peopleAndFamilies;
  const familyGraph=graph(people,families);
  function checkPair(a,b) {
    const {groups}=find(familyGraph,a,b);
    const keys=new Set(groups.flatMap(g=>g.paths.map(p=>JSON.stringify(p.map(e=>[e.from,e.kind,e.to])))));
    const output=view(people,families,a,b);
    if(!keys.size) {
      assert.equal(below(output,"h3")[0].textContent,"Связь в этом древе не найдена");
      assert.equal(below(output,"ol").length,0);
      assert.equal(below(output,"details").length,0);
      return false;
    }
    const [main,details]=output.children;
    assert.equal(below(main,"ol").length,1);
    assert.equal(below(main,"details").length,0);
    assert.equal(below(output,"ol").length,keys.size);
    assert.equal(below(output,"details").length,keys.size>1?1:0);
    if(keys.size>1)assert.equal(details.children[0].textContent,`Альтернативные цепочки (${keys.size-1})`);
    if(!groups.some(g=>g.confirmed))assert.equal(main.children[0].className,"badge hypothesis");
    return true;
  }
  // Old shared ancestry can be revised as evidence changes; the original URL
  // must still render the graph accurately, with or without a connecting path.
  checkPair("p91","p95");
  assert(checkPair("p41","p126"),"the documented Kensha household hypothesis is present");
});

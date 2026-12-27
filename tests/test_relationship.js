"use strict";
const {test}=require("node:test");
const assert=require("node:assert/strict");
const {graph,find,reverse,step,label}=require("../scripts/relationship.js");
function fixture(people) {
  const p=Object.fromEntries(Object.entries(people).map(([id,sex])=>[id,{sex,masked:sex==="?"}]));
  const fs=[];
  const family=(partners,children,status="confirmed",marriageRecorded=false)=>fs.push({partners,children,status,marriageRecorded});
  const marry=(a,b)=>family([a,b],[],"confirmed",true);
  const routes=(a,b)=>find(graph(p,fs),a,b);
  const names=(a,b)=>routes(a,b).groups.map(g=>label(p,g.paths[0]));
  const check=(a,b,forward,back)=>{assert(names(a,b).includes(forward),names(a,b));assert(names(b,a).includes(back),names(b,a));
    const actual=routes(a,b).groups.map(g=>label(p,reverse(g.paths[0])));assert(actual.includes(back),actual);};
  return {p,fs,family,marry,routes,names,check};
}
test("ancestors, unknown sex, both directions, cousins, incomplete parentage",()=>{
  const {family,check,names}=fixture({a:"M",b:"?",c:"F",d:"M",e:"F",f:"M",g:"F"});
  family(["b"],["a"]);family(["c"],["b","d"]);family(["d"],["e"]);family(["e"],["f"]);family(["f"],["g"]);
  check("a","c","бабушка","внук");check("a","b","родитель","сын");check("a","d","дядя","племянник");check("a","e","двоюродная сестра","двоюродный брат");
  check("d","g","правнучка","прадедушка");
  assert.deepEqual(names("b","d"),["брат"]);
  assert.deepEqual(names("a","f"),["двоюродный племянник (сын двоюродной сестры)"]);
});
test("six directed named in-laws, marriage recorded, reverse independent",()=>{
  const {family,marry,check}=fixture({a:"M",w:"F",bw:"M",sw:"F",hw:"M",p:"?",h:"M",bh:"M",sh:"F",v:"F",q:"?",dad:"M",son:"M",wife:"F"});
  marry("a","w");family(["p"],["w","bw","sw"]);marry("sw","hw");
  check("a","bw","шурин (брат жены)","зять (муж сестры)");
  check("a","sw","свояченица (сестра жены)","зять (муж сестры)");
  check("a","hw","свояк (муж сестры жены)","свояк (муж сестры жены)");
  marry("v","h");family(["q"],["h","bh","sh"]);check("v","bh","деверь (брат мужа)","невестка (жена брата)");
  check("v","sh","золовка (сестра мужа)","невестка (жена брата)");
  family(["dad"],["son"]);marry("son","wife");check("dad","wife","невестка (жена сына)","свёкор (отец мужа)");
});
test("public sex alone names target, never role, name, or co-parentage",()=>{
  const {family,marry,names,routes,p}=fixture({a:"M",b:"?",c:"F",d:"?",e:"M",z:"F"});
  p.b.sex="F"; // A masked name does not override an explicitly recorded sex.
  p.b.name="hidden";family(["b","a"],["c"]);family(["d"],["b","e"]);
  assert.deepEqual(names("a","b"),["дочь → мать"]);assert.deepEqual(names("c","b"),["мать"]);
  marry("a","b");
  assert(names("a","e").includes("шурин (брат жены)"));
  assert.deepEqual(routes("a","z").groups,[]);
  assert.deepEqual(routes("no","a").groups,[]);
  assert.equal(names("b","b")[0],"один и тот же человек");
});
test("confirmed sibling group adds siblings without duplicating known-parent paths",()=>{
  const {family,names,routes}=fixture({a:"M",b:"M",c:"F",mother:"F",father:"M"});
  family(["father","mother"],["a","b"]);
  family([],["a","b","c"]);
  assert.deepEqual(names("a","b"),["брат"]);
  assert.deepEqual(names("a","c"),["сестра"]);
  assert.equal(routes("a","c").groups[0].paths[0][0].kind,"sib");
});
test("sibling group does not introduce a parent; statuses belong to edges",()=>{
  const {family,names,routes}=fixture({a:"M",b:"F",c:"?"});
  family([],["a","b"],"hypothesis");family([],["a","c"],"unverified");
  assert.deepEqual(names("a","b"),["сестра"]);assert(!routes("a","b").groups[0].confirmed);
  assert.equal(routes("a","c").groups[0].paths[0][0].status,"unverified");
});
test("show both shared ancestors, and shorter hypothesis alongside longer confirmed ancestry",()=>{
  const {family,routes,names}=fixture({a:"M",b:"F",c:"F",d:"M",g:"F",f:"M",x:"M"});
  family(["c"],["a"]);family(["d"],["b"]);family(["g","f"],["c","d"]);family(["x"],["a","b"],"hypothesis");
  const gs=routes("a","b").groups;
  assert.equal(gs[0].confirmed,true);assert.equal(gs[0].paths.length,2);
  assert.deepEqual(gs[0].paths.map(path=>path[1].to).sort(),["f","g"]);
  assert.deepEqual(names("a","b"),["двоюродная сестра","сестра"]);
  assert.equal(gs[1].confirmed,false);
});
test("cycle prevention and stronger direct evidence wins",()=>{
  const {p,family,routes}=fixture({a:"M",b:"M",c:"F",d:"F"});
  family(["b"],["a"],"hypothesis");family(["b"],["a"]);family(["c"],["b"]);family(["a"],["c"]);family(["d"],["c"]);
  assert.equal(routes("a","b").groups[0].paths[0][0].status,"confirmed");
  for(const g of routes("a","d").groups)for(const path of g.paths){
    const chain=["a",...path.map(e=>e.to)];assert.equal(new Set(chain).size,chain.length);
    assert(step(p,path[0]).length>0);
  }
});
test("routes through different parents of unequal evidence remain separate",()=>{
  const {family,routes}=fixture({a:"M",b:"F",mother:"F",father:"M"});
  family(["mother"],["a","b"]);family(["father"],["a","b"],"hypothesis");
  const gs=routes("a","b").groups;assert.equal(gs.length,2);
  assert.deepEqual(gs.map(g=>g.confirmed),[true,false]);
  assert.deepEqual(gs.map(g=>g.paths[0][0].to),["mother","father"]);
});
test("distinct marriage routes that happen to branch at the same offset are not grouped as blood ancestry",()=>{
  const {family,marry,routes}=fixture({a:"M",wife:"F",sister:"F",mother:"F",father:"M"});
  marry("a","wife");family(["mother","father"],["wife","sister"]);
  const gs=routes("a","sister").groups;assert.equal(gs.length,2);
  assert(gs.every(g=>g.paths.length===1));
});

test("a tentative parentless sibling shortcut does not duplicate a confirmed chain",()=>{
  const {family,routes}=fixture({a:"M",b:"F",brother:"M",sister:"F",parent:"M",peer:"F"});
  family(["brother"],["a"]);family(["sister"],["b"]);family(["parent"],["brother","sister"]);
  family([],["brother","sister","peer"],"hypothesis");
  for(const [x,y] of [["a","b"],["b","a"]]){
    const gs=routes(x,y).groups;
    assert.deepEqual(gs.map(g=>g.confirmed),[true]);
    assert(gs[0].paths[0].some(e=>e.to==="parent"));
  }
});

test("a genuinely different, longer tentative ancestry stays available",()=>{
  const {family,routes}=fixture({a:"M",b:"F",brother:"M",sister:"F",shared:"F",w:"M",x:"F",y:"M"});
  family(["shared"],["a","b"]);
  family(["brother"],["a"]);family(["sister"],["b"]);
  family(["w"],["brother"],"hypothesis");family(["x"],["sister"]);family(["y"],["w","x"]);
  const gs=routes("a","b").groups;
  assert.deepEqual(gs.map(g=>g.confirmed),[true,false]);
  assert.deepEqual(gs[1].paths[0].map(e=>e.to),["brother","w","y","x","sister","b"]);
});

test("public owner and p91 have one confirmed relation and no duplicate hypothesis",()=>{
  // Exercise the current published GEDCOM through the real renderer and stable public IDs.
  const path=require("node:path"), {execFileSync}=require("node:child_process");
  const cwd=path.resolve(__dirname,"..");
  const model=JSON.parse(execFileSync(process.env.PYTHON||"python3",["-B","-c",
    'from pathlib import Path; import json; from scripts.render import build_data, parse; '+
    'p=Path("data/public.ged"); b=json.loads(p.with_name("public-ids.json").read_text(encoding="utf-8")); '+
    'print(json.dumps(build_data(parse(p.read_text(encoding="utf-8-sig")),public=True,bookmarks=b)))'],
    {cwd,encoding:"utf8",maxBuffer:16*1024*1024}));
  assert.equal(model.people.p91.masked,true);
  const adj=graph(model.people,model.families);
  assert.equal(model.people.p91.sex,"F");
  assert.equal(label(model.people,find(adj,"p0","p91").groups.find(g=>g.confirmed).paths[0]),"четвероюродная сестра");
  for(const [x,y] of [["p0","p91"],["p91","p0"]]){
    const gs=find(adj,x,y).groups;
    assert(gs.some(g=>g.confirmed));
    assert(!gs.some(g=>g.paths.some(p=>p.some(e=>e.kind==="sib"&&e.status!=="confirmed"))));
    assert.equal(gs.filter(g=>!g.confirmed).length,0);
  }
});

test("sibling paths across two distinct incomplete households are not erased",()=>{
  const {family,routes}=fixture({a:"M",b:"F",bridge:"F"});
  family([],["a","bridge"],"hypothesis");family([],["bridge","b"],"hypothesis");
  const gs=routes("a","b").groups;assert.deepEqual(gs.map(g=>g.confirmed),[false]);
  assert.deepEqual(gs[0].paths[0].map(e=>e.to),["bridge","b"]);
});

test("third-generation collateral relations use recorded sex even for a masked name",()=>{
  const {p,family,routes,check}=fixture({a:"M",b:"M",x:"?",ay:"F",a2:"F",a3:"M",b2:"F",b3:"F",g:"M"});
  family(["x"],["a","ay"]);family(["a2"],["x"]);family(["a3"],["a2"]);
  family(["b2"],["b"]);family(["b3"],["b2"]);family(["g"],["a3","b3"],"hypothesis");
  check("a","b","троюродный дядя","троюродный племянник");
  check("ay","b","троюродный дядя","троюродная племянница");
  assert.equal(routes("a","b").groups[0].confirmed,false);
  p.b.sex="M"; p.b.masked=true;
  check("a","b","троюродный дядя","троюродный племянник");
  p.b.sex="";
  check("a","b","троюродный дядя или троюродная тётя","троюродный племянник");
  p.b.sex="F";
  check("a","b","троюродная тётя","троюродный племянник");
});

test("relationship view puts the role under its owner, before and after swapping",()=>{
  const {readFileSync}=require("node:fs");
  const {runInNewContext}=require("node:vm");
  const {join}=require("node:path");
  class Element {
    constructor(tag){this.tagName=tag;this.children=[];this.value="";this.className="";this.textContent="";}
    append(...children){this.children.push(...children);}
    replaceChildren(...children){this.children=children;}
    setAttribute(){}
    removeAttribute(){}
    addEventListener(){}
  }
  const context={document:{createElement:tag=>new Element(tag)}};
  runInNewContext(readFileSync(join(__dirname,"../scripts/relationship.js"),"utf8"),context);
  const panel=new Element("div"), events=[];
  const people=Object.fromEntries(Object.entries({n:"Племянник",u:"Дядя",father:"Отец",ancestor:"Дедушка"}).map(([id,name])=>[id,{name,sex:"M",aliases:[],maidenNames:[],romanized:[],birth:{},death:{},status:"confirmed"}]));
  const families=[
    {partners:["ancestor"],children:["u","father"],status:"hypothesis"},
    {partners:["father"],children:["n"],status:"confirmed"},
  ];
  const view=context.mountRelationship(panel,people,families,{personURL:id=>"/tree/#"+id,publicMeta:()=>"",onChange:(...ids)=>events.push(ids)});
  const controls=panel.children[2], output=panel.children[3];
  function check(slots){
    const [badge,grid,details]=output.children[0].children;
    assert.equal(badge.className,"badge hypothesis");
    assert.equal(details.tagName,"div");
    assert.equal(details.children[0].tagName,"h4");
    assert.equal(details.children[0].textContent,"Как нашли связь");
    assert.equal(details.children[1].tagName,"ol");
    assert.deepEqual(grid.children.map(card=>card.children.map((node,i)=>i===1?node.textContent:node.children[0].textContent)),slots);
    assert.equal(details.children[1].children[0].children[0].href,"/tree/#"+(slots[0][0]==="Племянник"?"n":"u"));
  }
  view.set("n","u");
  check([["Племянник","племянник","Дядя"],["Дядя","дядя","Племянник"]]);
  controls.children[1].onclick();
  check([["Дядя","дядя","Племянник"],["Племянник","племянник","Дядя"]]);
  assert.deepEqual(events,[["u","n"]]);
  view.set("n","n");
  assert.equal(output.children[0].textContent,"Выбран один и тот же человек");
});


test("household membership alone creates no descent path and preserves marriage",()=>{
  const {fs,family,routes}=fixture({a:"M",b:"F",c:"?",d:"?"});
  family(["a","b"],["c","d"],"confirmed",true);
  fs[0].householdChildren=["d"];
  assert.equal(routes("c","d").groups.length,0);
  assert.equal(routes("a","d").groups.length,0);
  assert.equal(routes("a","b").groups.length,1);
  assert.equal(routes("a","c").groups.length,1);
});

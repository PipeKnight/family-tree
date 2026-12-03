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
  assert.deepEqual(names("a","f"),["сын двоюродной сестры"]);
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
  p.b.sex="F"; // deliberately adversarial: even if present it must not be used.
  p.b.name="hidden";family(["b","a"],["c"]);family(["d"],["b","e"]);
  assert.deepEqual(names("a","b"),["дочь → родитель"]);assert.deepEqual(names("c","b"),["родитель"]);
  marry("a","b");
  assert(names("a","e").includes("супруг или супруга → брат"));
  assert.deepEqual(routes("a","z").groups,[]);
  assert.deepEqual(routes("no","a").groups,[]);
  assert.equal(names("b","b")[0],"один и тот же человек");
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

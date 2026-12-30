/* Original directional relationship calculator. It consumes only the existing
   viewer projection: never consult a role, inferred sex, or a private tree. */
const FamilyRelationships = (() => {
  "use strict";
  const inverse = {up:"down",down:"up",mate:"mate",sib:"sib"};
  function graph(people, families) {
    const adj = new Map(Object.keys(people).map(id => [id, new Map()]));
    function add(a,b,kind,status,household=""){
      if(a===b || !adj.has(a) || !adj.has(b)) return;
      const key=b+":"+kind+(household?":"+household:""), prev=adj.get(a).get(key);
      // Do not let a second, less certain family downgrade a supported edge.
      if(!prev || (status==="confirmed" && prev.status!=="confirmed"))
        adj.get(a).set(key,{from:a,to:b,kind,status,household});
    }
    function pair(a,b,k,s,h){add(a,b,k,s,h);add(b,a,inverse[k],s,h);}
    for(const [household,f] of Object.entries(families)){
      const ps=[...new Set(f.partners)], cs=[...new Set(f.children)].filter(c=>!f.householdChildren?.includes(c));
      for(const p of ps) for(const c of cs) pair(c,p,"up",f.status);
      if(f.marriageRecorded===true && ps.length===2) pair(ps[0],ps[1],"mate",f.status);
      if(!ps.length) for(let i=0;i<cs.length;i++) for(const c of cs.slice(i+1)) pair(cs[i],c,"sib",f.status,household);
    }
    function redundantSibling(e){
      if(e.kind!=="sib")return false;
      // This shortcut says only that the two people are siblings. A shared
      // confirmed parent already supports that very same step. Drop it
      // before searching, so it cannot hide a genuinely different route.
      return [...adj.get(e.from).values()].some(link=>link.kind==="up" && link.status==="confirmed" &&
        adj.get(e.to).get(link.to+":up")?.status==="confirmed");
    }
    return new Map([...adj].map(([id,es])=>[id,[...es.values()].filter(e=>!redundantSibling(e))
      .sort((a,b)=>a.to.localeCompare(b.to,"en",{numeric:true}) || a.kind.localeCompare(b.kind))]));
  }
  function reverse(path){return path.slice().reverse().map(e=>({...e,from:e.to,to:e.from,kind:inverse[e.kind]}));}
  const choice=(sex,m,f,n)=>sex==="M"?m:sex==="F"?f:n;
  const sex=(p,id)=>p[id]?.sex;
  const words={
    up:["отец","мать","родитель"], down:["сын","дочь","ребёнок"],
    mate:["муж","жена","супруг или супруга"], sib:["брат","сестра","брат или сестра"],
  };
  function step(people,e){return choice(sex(people,e.to),...words[e.kind]);}
  const cousins=["","","двоюродн","троюродн","четвероюродн","пятиюродн","шестиюродн"];
  function label(people,path,{chainFallback=true}={}) {
    if(!path.length)return "один и тот же человек";
    const g=sex(people,path.at(-1).to), k=path.map(e=>e.kind).join(" ");
    if(path.length===1)return step(people,path[0]);
    const d=path.filter(e=>e.kind==="down").length, u=path.length-d;
    if(path.every(e=>e.kind==="up") || path.every(e=>e.kind==="down")){
      const n=path.length, up=u>0;
      if(n>6 || !["F","M"].includes(g))return (up?"предок":"потомок")+" (поколений: "+n+")";
      const pre="пра".repeat(n-2);
      return pre+(up?choice(g,"дедушка","бабушка",""):choice(g,"внук","внучка",""));
    }
    if(/^(?:up )+down(?: down)*$/.test(k)){
      if(u===1 && d===1)return choice(g,"брат","сестра","брат или сестра");
      if(u===2 && d===1)return choice(g,"дядя","тётя","брат или сестра родителя");
      if(u===1 && d===2)return choice(g,"племянник","племянница","ребёнок брата или сестры");
      if(u===d && cousins[u]) return choice(g,cousins[u]+"ый брат",cousins[u]+"ая сестра",cousins[u]+"ый брат или "+cousins[u]+"ая сестра");
      if(d>=2 && u===d+1 && cousins[d]){
        const c=cousins[d];
        return choice(g,c+"ый дядя",c+"ая тётя",c+"ый дядя или "+c+"ая тётя");
      }
      if(u>=2 && d===u+1 && cousins[u]){
        const c=cousins[u], s=sex(people,path.at(-2).to);
        const title=choice(g,c+"ый племянник",c+"ая племянница",c+"ый племянник или "+c+"ая племянница");
        return s==="M" || s==="F"
          ? title+" ("+choice(g,"сын","дочь","ребёнок")+" "+c+(s==="M"?"ого брата":"ой сестры")+")"
          : title;
      }
      return "через общего предка: вверх на "+u+", вниз на "+d;
    }
    // Reduce a real up→down sibling connection for naming only. Keep both
    // original edges (and their actual evidence) in the displayed chain.
    const steps=[];
    for(let i=0;i<path.length;i++){
      const e=path[i];
      if(e.kind==="up" && path[i+1]?.kind==="down"){
        steps.push({kind:"sib",to:path[++i].to});continue;
      }
      steps.push(e);
    }
    const key=steps.map(e=>e.kind).join(" "), mid=sex(people,steps[0].to), mid2=steps[1] && sex(people,steps[1].to);
    if(key==="mate sib" && mid==="M")return choice(g,"деверь (брат мужа)","золовка (сестра мужа)","брат или сестра мужа");
    if(key==="mate sib" && mid==="F")return choice(g,"шурин (брат жены)","свояченица (сестра жены)","брат или сестра жены");
    if(key==="mate sib mate" && mid==="F" && mid2==="F" && g==="M")return "свояк (муж сестры жены)";
    if(key==="sib mate" && mid==="M" && g==="F")return "невестка (жена брата)";
    if(key==="down mate" && mid==="M" && g==="F")return "невестка (жена сына)";
    if(key==="down mate" && mid==="F" && g==="M")return "зять (муж дочери)";
    if(key==="sib mate" && mid==="F" && g==="M")return "зять (муж сестры)";
    if(key==="mate up" && mid==="M")return choice(g,"свёкор (отец мужа)","свекровь (мать мужа)","родитель мужа");
    if(key==="mate up" && mid==="F")return choice(g,"тесть (отец жены)","тёща (мать жены)","родитель жены");
    // A single sibling bridge can name a cousin relationship without inventing
    // a common parent record. Use the existing chain and its evidence status.
    if(/^(?:up )+sib(?: down)+$/.test(k)){
      const ups=path.filter(e=>e.kind==="up").length;
      const downs=path.filter(e=>e.kind==="down").length;
      const prefix=cousins[ups+1];
      if(ups===downs && prefix)
        return choice(g,prefix+"ый брат",prefix+"ая сестра",prefix+"ый брат или "+prefix+"ая сестра");
    }
    if(key==="up sib")return choice(g,"дядя","тётя","брат или сестра родителя");
    if(key==="sib down")return choice(g,"племянник","племянница","ребёнок брата или сестры");
    if(steps.length===1)return step(people,steps[0]);
    // Plain-language chain when there is no unambiguous single word.
    return chainFallback ? steps.map(e=>step(people,e)).join(" → ") : null;
  }
  function groupKey(path) {
    const pure=/^(?:up )+down(?: down)*$/.test(path.map(e=>e.kind).join(" "));
    const peak=pure?path.findIndex((e,i)=>e.kind==="up" && path[i+1]?.kind==="down"):-1;
    // Omit just the shared ancestor when the rest is identical; preserve the
    // names of BOTH common ancestors in the UI, never merge marriage routes.
    return path.map((e,i)=>[e.kind,i===peak?"*":e.to,e.status].join(":")).join("|");
  }
  // BFS over (person, descent phase) for simple common-ancestor paths, and
  // separately over (person) for household/marriage paths. Collect tied
  // shortest paths, using bounded backtracking rather than all simple paths.
  function shortest(adj,a,b,blood,evidence){
    const needsTentative=evidence==="tentative";
    const state=(id,phase,tentative,household)=>JSON.stringify([id,phase,needsTentative&&tentative,household]);
    const start=state(a,0,false,""), queue=[[a,0,false,""]];
    const dist=new Map([[start,0]]), prior=new Map(), ends=[];
    let best=Infinity, capped=false;
    for(let i=0;i<queue.length;i++){
      const [id,phase,tentative,household]=queue[i], here=state(id,phase,tentative,household), depth=dist.get(here);
      if(depth>=best)continue;
      for(const e of adj.get(id)){
        if((evidence==="confirmed" && e.status!=="confirmed") || e.to===a)continue;
        if(blood && (e.kind==="mate" || e.kind==="sib" || (phase===1 && e.kind==="up")))continue;
        // A parentless household is one sibling step between any two members,
        // not an alternate lineage through each of their shared siblings.
        if(e.household && e.household===household)continue;
        const uncertain=tentative || e.status!=="confirmed";
        if(needsTentative && e.to===b && !uncertain)continue;
        const ph=Number(blood && (phase===1 || e.kind==="down")), next=state(e.to,ph,uncertain,e.household);
        if(!dist.has(next)){
          dist.set(next,depth+1);prior.set(next,[]);queue.push([e.to,ph,uncertain,e.household]);
          if(e.to===b){best=depth+1;ends.push(next);}
        }
        if(dist.get(next)===depth+1)prior.get(next).push([here,e]);
      }
    }
    const paths=[], visited=new Set([b]);let budget=12000;
    function trace(key,back){
      if(paths.length>=48 || --budget<0){capped=true;return;}
      if(key===start){paths.push(back.slice().reverse());return;}
      for(const [prev,e] of prior.get(key)||[]){
        if(visited.has(e.from))continue;
        visited.add(e.from);back.push(e);trace(prev,back);back.pop();visited.delete(e.from);
        if(capped)return;
      }
    }
    for(const end of ends)trace(end,[]);
    return {paths,capped};
  }
  function find(adj,a,b) {
    if(!adj.has(a)||!adj.has(b))return {groups:[],capped:false};
    if(a===b)return {groups:[{paths:[[]],confirmed:true}],capped:false};
    const groups=new Map(), seen=new Set();let capped=false;
    const searches=[["confirmed",true],["confirmed",false],["any",true],["any",false]];
    // A longer, genuinely different possible line of ancestry still matters
    // even if the ordinary shortest path was already confirmed.
    for(const [evidence,blood] of [...searches,["tentative",true]]){
      const r=shortest(adj,a,b,blood,evidence);capped ||= r.capped;
      for(const p of r.paths){
        const s=p.map(e=>e.kind+":"+e.to+":"+e.status).join("|");
        if(seen.has(s))continue;
        seen.add(s);
        const key=groupKey(p);
        if(!groups.has(key))groups.set(key,{paths:[],confirmed:p.every(e=>e.status==="confirmed")});
        groups.get(key).paths.push(p);
      }
    }
    return {groups:[...groups.values()],capped};
  }
  // Collapse at the presentation boundary: routes are evidence, not distinct
  // kinship titles. Never let a shorter hypothesis displace a confirmed route.
  function displayRoutes(people,groups,recordedParents) {
    const routes=new Map(), key=p=>JSON.stringify(p.map(e=>[e.from,e.kind,e.to]));
    for(const g of groups)for(const path of g.paths){
      const k=key(path), back=reverse(path), otherKey=key(back);
      const roles=[back,path].map(p=>{
        const title=label(people,p,{chainFallback:false});
        if(!title||p.length!==2||p[0].kind!=="up"||p[1].kind!=="down"||!recordedParents)return title;
        const left=recordedParents.get(p[0].from), right=recordedParents.get(p[1].to);
        if(!left||!right)return title;
        const shared=[...left].filter(id=>right.has(id));
        if(shared.length!==1||shared[0]!==p[0].to)return title;
        const sex=people[shared[0]]?.sex;
        return title+(sex==="M"?" по отцу":sex==="F"?" по матери":"");
      });
      const route={path,roles,uncertain:path.filter(e=>e.status!=="confirmed").length,
        named:roles.filter(Boolean).length,stable:k<otherKey?k:otherKey};
      const prev=routes.get(k);
      if(!prev || route.uncertain<prev.uncertain)routes.set(k,route);
    }
    return [...routes.values()].sort((a,b)=>
      Number(a.uncertain>0)-Number(b.uncertain>0) || b.named-a.named ||
      a.uncertain-b.uncertain || a.path.length-b.path.length ||
      (a.stable<b.stable?-1:a.stable>b.stable?1:0));
  }
  return {graph,find,reverse,step,label,displayRoutes};
})();
if(typeof module!=="undefined" && module.exports)module.exports=FamilyRelationships;

/* Mounted lazily only on the relationship route. No external requests. */
function mountRelationship(panel, people, families, {personURL, publicMeta, onChange}) {
  const adjacency=FamilyRelationships.graph(people,families);
  const recordedParents=new Map();
  for(const family of Object.values(families)){
    if(family.distinctParentage)continue;
    for(const child of family.children){
      if(!recordedParents.has(child))recordedParents.set(child,new Set());
      for(const parent of family.partners)recordedParents.get(child).add(parent);
    }
  }
  const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n;};
  const normalize=value=>value.toLocaleLowerCase("ru").normalize("NFC").replaceAll("ё","е").trim();
  const ids=Object.keys(people).sort((a,b)=>people[a].name.localeCompare(people[b].name,"ru")||a.localeCompare(b,"en",{numeric:true}));
  const index=new Map(ids.map(id=>{const p=people[id];return [id,normalize((p.masked?[p.name,id]:[p.name,...p.aliases,...p.maidenNames,...p.romanized,p.birth.date,p.death.date,id]).join(" "))];}));
  const pickerRow=el("div",null,"rel-pickers"), result=el("div");result.id="rel-result";result.setAttribute("aria-live","polite");
  const pair=["",""], pickers=[];
  const h=el("h2","Кто кому кем приходится?");
  const intro=el("p","Выберите двух людей. Под каждым именем будет показано, кем этот человек приходится другому.","muted");
  panel.append(h,intro,pickerRow,result);
  function accept(i,id){pair[i]=id;pickers[i].set(id);onChange(...pair);display();}
  function makePicker(i,title) {
    const wrap=el("div",null,"rel-picker"), label=el("label",title), inp=el("input"), list=el("div");
    inp.type="search";inp.autocomplete="off";inp.placeholder="Имя, фамилия или год";inp.id="rel-person-"+i;
    label.htmlFor=inp.id;list.id=inp.id+"-options";list.hidden=true;
    inp.setAttribute("role","combobox");inp.setAttribute("aria-autocomplete","list");inp.setAttribute("aria-controls",list.id);inp.setAttribute("aria-expanded","false");list.setAttribute("role","listbox");list.setAttribute("aria-label",title);
    wrap.append(label,inp,list);let matches=[],active=-1;
    function close(){list.hidden=true;inp.setAttribute("aria-expanded","false");inp.removeAttribute("aria-activedescendant");active=-1;}
    function mark(next){
      if(!matches.length)return;
      active=Math.min(matches.length-1,Math.max(0,next));
      [...list.children].forEach((opt,k)=>opt.setAttribute("aria-selected",String(k===active)));
      const opt=list.children[active];inp.setAttribute("aria-activedescendant",opt.id);opt.scrollIntoView({block:"nearest"});
    }
    function open(all=false){
      const tokens=normalize(all?"":inp.value).split(/\s+/).filter(Boolean);
      matches=ids.filter(id=>tokens.every(t=>index.get(id).includes(t)));
      active=-1;inp.removeAttribute("aria-activedescendant");list.replaceChildren();
      for(const [j,id] of matches.entries()){
        const p=people[id],opt=el("div",null,"rel-option");opt.id=inp.id+"-opt-"+j;opt.setAttribute("role","option");opt.setAttribute("aria-selected","false");
        const evidence=p.status==="confirmed"?"":"? Гипотеза";
        const metadata=p.masked?[evidence,id]:[publicMeta(p),p.identityHint,evidence,id];
        opt.append(el("strong",p.displayName||p.name),el("small",metadata.filter(Boolean).join(" · ")));
        opt.addEventListener("pointerdown",e=>e.preventDefault());
        opt.addEventListener("click",()=>accept(i,id));list.append(opt);
      }
      if(!matches.length)list.append(el("div","Совпадений нет","rel-option"));
      list.hidden=false;inp.setAttribute("aria-expanded","true");
    }
    inp.addEventListener("focus",()=>open(Boolean(pair[i])));
    inp.addEventListener("click",()=>{if(list.hidden)open(Boolean(pair[i]));});
    inp.addEventListener("input",()=>{if(pair[i]){pair[i]="";onChange(...pair);display();}open();});
    inp.addEventListener("blur",close);
    inp.addEventListener("keydown",ev=>{
      if(ev.key==="Escape"){close();return;}
      if(ev.key==="ArrowDown"||ev.key==="ArrowUp"){ev.preventDefault();if(list.hidden)open(Boolean(pair[i]));mark(active===-1?(ev.key==="ArrowUp"?matches.length-1:0):active+(ev.key==="ArrowDown"?1:-1));}
      if(ev.key==="Enter"&&!list.hidden&&matches.length){ev.preventDefault();accept(i,matches[Math.max(0,active)]);}
    });
    return {wrap,set(id){inp.value=id?(people[id].displayName||people[id].name):"";close();}};
  }
  pickers.push(makePicker(0,"Первый человек"),makePicker(1,"Второй человек"));
  const swap=el("button",null,"rel-swap");swap.type="button";
  const swapIcon=el("span","⇄");swapIcon.setAttribute("aria-hidden","true");swap.append(swapIcon);
  swap.setAttribute("aria-label","Поменять людей местами");swap.title="Поменять людей местами";
  swap.onclick=()=>{set(pair[1],pair[0]);onChange(...pair);};
  pickerRow.append(pickers[0].wrap,swap,pickers[1].wrap);
  function personLink(id){const a=el("a",people[id].displayName||people[id].name);a.href=personURL(id);return a;}
  function chain(a,path){
    const ol=el("ol",null,"rel-chain"),first=el("li");first.append(personLink(a));ol.append(first);
    for(const e of path){
      const li=el("li"), tag=e.status==="confirmed"?"":" · гипотеза";
      li.append(el("span","→ "+FamilyRelationships.step(people,e)+tag+" →","rel-edge"+(tag?" uncertain":"")),personLink(e.to));ol.append(li);
    }
    return ol;
  }
  function roleCard(subject, counterpart, label){
    const card=el("div",null,"rel-role-card"), name=el("h4",null,"rel-role-person");
    name.append(personLink(subject));
    const context=el("p","Кому приходится: ","rel-role-context");context.append(personLink(counterpart));
    card.append(name,el("p",label,"rel-role-label"),context);
    return card;
  }
  function display(){
    result.replaceChildren();swap.disabled=!pair.some(Boolean);
    const [a,b]=pair;if(!a||!b)return;
    const {groups,capped}=FamilyRelationships.find(adjacency,a,b);
    if(!groups.length){result.append(el("h3","Связь в этом древе не найдена"),el("p","Это не исключает родства: в записях может не хватать связей.","muted"));return;}
    if(a===b){result.append(el("h3","Выбран один и тот же человек"),personLink(a));return;}
    const [main,...others]=FamilyRelationships.displayRoutes(people,groups,recordedParents);
    const badge=r=>el("span",r.uncertain?"Гипотеза: в цепочке есть неподтверждённые звенья":"Подтверждённая связь",
      "badge "+(r.uncertain?"hypothesis":"confirmed"));
    const section=el("section",null,"rel-result"),explanation=el("div",null,"rel-explanation");
    section.append(badge(main));
    if(main.named){
      const cards=el("div",null,"rel-role-grid"),fallback="Связь через семейные ветви";
      // Following the path from a to b describes b's role, not a's.
      cards.append(roleCard(a,b,main.roles[0]||fallback),roleCard(b,a,main.roles[1]||fallback));
      section.append(cards);
    }else{
      section.append(el("h3","Связь через семейные ветви","rel-role-label"));
      const bridge=main.path.find((e,i)=>e.kind==="down" && main.path[i+1]?.kind==="up");
      if(bridge){
        const note=el("p","Ветви соединяются через общего ребёнка двух родителей: ","muted");
        note.append(personLink(bridge.to),". Такая цепочка сама по себе не доказывает кровного родства выбранных людей.");
        section.append(note);
      }else{
        section.append(el("p","Для этой цепочки нет точного названия в словаре древа.","muted"));
      }
    }
    explanation.append(el("h4","Как нашли связь","rel-explanation-heading"),chain(a,main.path));
    section.append(explanation);result.append(section);
    if(others.length){
      const more=el("details",null,"rel-alternatives");
      more.append(el("summary","Альтернативные цепочки ("+others.length+")"));
      for(const [i,r] of others.entries()){
        const alt=el("div",null,"rel-result");
        alt.append(el("h4","Цепочка "+(i+2),"rel-explanation-heading"),badge(r));
        if(r.roles.some((role,j)=>role && role!==main.roles[j])){
          const cards=el("div",null,"rel-role-grid");
          [a,b].forEach((id,j)=>cards.append(roleCard(id,j?a:b,r.roles[j]||"Связь через семейные ветви")));
          alt.append(cards);
        }
        alt.append(chain(a,r.path));more.append(alt);
      }
      result.append(more);
    }
    if(capped)result.append(el("p","При большом числе равнозначных путей показана только часть.","muted"));
  }
  function set(a,b){[a,b].forEach((id,i)=>{pair[i]=Object.hasOwn(people,id)?id:"";pickers[i].set(pair[i]);});display();}
  return {set};
}

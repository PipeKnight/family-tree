function mountAncestors(people, links, owner, {onOpen, onHome, onClose, lifeSpan}) {
  const $=id=>document.getElementById(id);
  const H=72, W=222, GAP=24, ROW=105, TOP=49, PAD=28, limit=1200;
  const colors={left:"#266891",right:"#844e78",middle:"#576674"};
  const fills={left:["#edf5fb","#c7dfef"],right:["#f7eef6","#e7d0e3"],middle:["#f1f3f6","#d6dfe7"]};
  const board=$("anc-board"), view=$("anc-svg"), space=$("anc-space");
  let root=owner, zoom=1, dims={w:1000,h:700,rootX:500,rootY:500}, number=0, clipped=false;
  const cards=new Map();
  const ns="http://www.w3.org/2000/svg";
  function s(tag,attr={},name){const e=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attr))e.setAttribute(k,v);if(name!==undefined)e.textContent=name;return e;}
  function edgeList(id){
    const filtered=links[id]||[];
    const rank={confirmed:3,hypothesis:2,unverified:1}, got=new Map();
    for(const e of filtered){
      const old=got.get(e.id);
      if(!old||rank[e.status]>rank[old.status])got.set(e.id,e);
      else if(rank[e.status]===rank[old.status]&&e.role!==old.role)got.set(e.id,{...old,role:0});
    }
    return [...got.values()].sort((a,b)=>a.role-b.role||rank[b.status]-rank[a.status]||people[a.id].name.localeCompare(people[b.id].name,"ru"));
  }
  function grow(id, depth, visited, status, role, branch){
    if(visited.has(id))return null;
    if(number>=limit){clipped=true;return null;}
    number++;const path=new Set(visited).add(id);
    const parents=edgeList(id).map(e=>
      grow(e.id,depth+1,path,e.status,e.role,depth?branch:e.role===-1?"left":e.role===1?"right":"middle")).filter(Boolean);
    return {id,depth,status,role,branch,parents};
  }
  // Place father subtrees first, then unclassified parent roles, then mother subtrees.
  // Reserve room on missing sides so a sole father still sits left, a sole mother right.
  function arrange(n){
    for(const p of n.parents)arrange(p);
    let pos=0;
    for(const p of n.parents){p.start=pos;pos+=p.total+GAP;}
    const neg=n.parents.filter(a=>a.role===-1), plus=n.parents.filter(a=>a.role===1), mid=n.parents.filter(a=>a.role===0);
    const ax=p=>p.start+p.at;
    if(neg.length&&plus.length)
      n.at=n.depth?(ax(neg.at(-1))+ax(plus[0]))/2:(neg.at(-1).start+neg.at(-1).total+plus[0].start)/2;
    else if(neg.length)n.at=n.depth?Math.max(...neg.map(ax))+54:neg.at(-1).start+neg.at(-1).total+12;
    else if(plus.length)n.at=n.depth?Math.min(...plus.map(ax))-54:plus[0].start-12;
    else if(mid.length)n.at=(pos-GAP)/2;
    else n.at=W/2;
    if(n.at<W/2){const delta=W/2-n.at;n.at+=delta;pos+=delta;for(const p of n.parents)p.start+=delta;}
    n.total=Math.max(W,n.at+W/2,pos-GAP);
  }
  function flatten(n, start, rows, out){
    n.x=Math.round(start+n.at);n.y=TOP+(rows-n.depth)*ROW;out.push(n);
    for(const p of n.parents)flatten(p,start+p.start,rows,out);
  }
  const clamp=(n,min,max)=>Math.min(max,Math.max(min,n));
  function point(x,y){
    return [(board.scrollLeft+x-board.clientWidth/2)/zoom,(board.scrollTop+y-board.clientHeight/2)/zoom];
  }
  function camera(value,[px,py],x=board.clientWidth/2,y=board.clientHeight/2){
    zoom=clamp(value,.08,1.7);
    const w=board.clientWidth,h=board.clientHeight,width=dims.w*zoom,height=dims.h*zoom;
    space.style.width=Math.ceil(width+w)+"px";space.style.height=Math.ceil(height+h)+"px";
    view.style.left=w/2+"px";view.style.top=h/2+"px";
    view.setAttribute("width",width);view.setAttribute("height",height);
    $("anc-scale").textContent=Math.round(zoom*100)+"%";
    board.scrollTo(px*zoom+w/2-x,py*zoom+h/2-y);
  }
  function canvasSize(mode){
    const w=board.clientWidth,h=board.clientHeight;
    const fit=Math.min((w-16)/dims.w,(h-16)/dims.h,1);
    if(mode==="fit")camera(fit,[dims.w/2,dims.h/2]);
    else if(mode==="start")camera(Math.max(.55,fit),[dims.rootX,dims.rootY],w/2,h*.78);
    else camera(zoom*(mode==="in"?1.24:1/1.24),point(w/2,h/2));
  }
  function svgText(x,y,value,attr={}){return s("text",{x,y,"text-anchor":"middle",fill:"#203648",...attr},value);}
  function label(p,x,y,name){
    const short=name.length>51?name.slice(0,49)+"…":name;
    let words=short.split(" "), lines=[""];
    for(const word of words){
      const test=lines.at(-1)+" "+word;
      if(test.trim().length>22&&lines.at(-1)&&lines.length<2)lines.push(word);
      else lines[lines.length-1]=test.trim();
    }
    for(const [i,l] of lines.entries())p.append(svgText(x,y+i*17,l,{"font-weight":"700","font-size":l.length>23?12:14,class:"anc-name"}));
  }
  function paint(mode="start"){
    number=0;clipped=false;
    const n=grow(root,0,new Set(),"confirmed",0,"middle");arrange(n);
    const generation=a=>Math.max(a.depth,...a.parents.map(generation));
    const depth=generation(n), all=[];flatten(n,PAD,depth,all);
    dims={w:Math.max(n.total+PAD*2+85,405),h:TOP+(depth+1)*ROW,rootX:n.x,rootY:n.y};
    cards.clear();view.replaceChildren();view.setAttribute("viewBox","0 0 "+dims.w+" "+dims.h);
    view.setAttribute("role","group");view.setAttribute("aria-label","Предки: "+labelName(people[root]));
    const only=new Set(all.slice(1).map(a=>a.id));
    const left=new Set(all.filter(a=>a.branch==="left").map(a=>a.id));
    const right=new Set(all.filter(a=>a.branch==="right").map(a=>a.id));
    $("anc-count").textContent="Предков: "+only.size+" · поколений: "+depth+" · по отцу: "+left.size+" · по матери: "+right.size+
       (clipped?" · показана часть схемы":"")+(only.size?"":" · родители не указаны");
    for(const [l,u,co] of [[0,n.x,"#f1f7fc"],[n.x,dims.w,"#faf2f8"]])
      if(n.parents.length)view.append(s("rect",{x:l+4,y:5,width:Math.max(1,u-l-8),height:Math.max(1,n.y-46),rx:13,fill:co,opacity:.85}));
    for(let i=0;i<depth+1;i++){
      const y=TOP+i*ROW;view.append(svgText(dims.w-12,y-10,i===depth?"Точка отсчёта":"Поколение "+(depth-i),{"text-anchor":"end","font-size":10,fill:"#586d7b"}));
    }
    for(const a of all){
      for(const p of a.parents){
        const y0=p.y+H/2,y1=a.y-H/2,join=Math.round((y0+y1)/2);
        const tentative=p.status!=="confirmed";
        view.append(s("path",{d:"M"+p.x+","+y0+" V"+join+" H"+a.x+" V"+y1,stroke:colors[p.branch],
          class:"anc-wire anc-wire--"+(tentative?"hypothesis":"confirmed"),
          "stroke-width":tentative?2:2.2,fill:"none"}));
      }
    }
    for(const a of all){
      const p=people[a.id], palette=fills[a.branch], isRoot=!a.depth;
      const tentative=a.status!=="confirmed"||displayStatus(p.status)==="hypothesis"||(p.nameEvidence==="hypothesis"||p.surnameEvidence==="hypothesis");
      const g=s("g",{class:"anc-card",role:"button",tabindex:0,"data-person":a.id,"data-role":a.role,
        "data-depth":a.depth,"data-branch":a.branch,"data-status":a.status,
        "aria-controls":"graph-details","aria-expanded":"false",
        "aria-label":labelName(p)+(tentative?"; гипотеза":"")});
      g.append(s("title",{},labelName(p)+" · "+(isRoot?"Точка отсчёта":["Отец","Роль не указана","Мать"][a.role+1])+
        (a.status==="confirmed"?"":" · Гипотеза")+" · открыть карточку"));
      g.append(s("rect",{x:a.x-W/2,y:a.y-H/2,width:W,height:H,rx:11,
        class:"anc-box",fill:isRoot?"#dcebf6":"#fff",stroke:isRoot?"#4d7897":palette[1],"stroke-width":1.5}));
      if(tentative){
        g.append(s("circle",{cx:a.x+W/2-14,cy:a.y-H/2+14,r:9,fill:"#f9e6d1",stroke:"#b87539"}));
        g.append(svgText(a.x+W/2-14,a.y-H/2+18,"?",{"font-weight":"800","font-size":12,fill:"#84400e"}));
      }
      const role=isRoot?"ТОЧКА ОТСЧЁТА":a.role===-1?"ОТЕЦ":a.role===1?"МАТЬ":"РОЛЬ НЕ УКАЗАНА";
      g.append(svgText(a.x,a.y-18,role,{"font-weight":"800","font-size":10,fill:colors[a.branch]}));
      label(g,a.x,a.y-1,labelName(p));
      const dates=lifeSpan(p);
      if(dates&&!p.masked&&(p.birth.date||p.death.date))g.append(svgText(a.x,a.y+29,dates,{"font-size":10,fill:"#536776"}));
      g.addEventListener("click",()=>onOpen(a.id));
      g.addEventListener("keydown",ev=>{if(ev.key==="Enter"||ev.key===" "){ev.preventDefault();onOpen(a.id);}});
      view.append(g);
      if(!cards.has(a.id))cards.set(a.id,[]);
      cards.get(a.id).push(g);
      for(const name of g.querySelectorAll(".anc-name")){
        if(name.getComputedTextLength()>W-22){
          name.setAttribute("textLength",W-22);name.setAttribute("lengthAdjust","spacingAndGlyphs");
        }
      }
    }
    canvasSize(mode);
  }
  $("anc-minus").onclick=()=>canvasSize("out");$("anc-plus").onclick=()=>canvasSize("in");
  $("anc-fit").onclick=()=>canvasSize("fit");$("anc-home").onclick=onHome;
  board.addEventListener("keydown",ev=>{
    if(ev.key==="Escape"){onClose();return;}
    if(ev.target!==board||ev.ctrlKey||ev.altKey||ev.metaKey)return;
    if(["+","=","-"].includes(ev.key)){ev.preventDefault();canvasSize(ev.key==="-"?"out":"in");}
  });
  let drag=null, suppressClick=false;
  board.addEventListener("pointerdown",ev=>{
    if(ev.pointerType==="touch"){suppressClick=false;return;}
    if(!ev.isPrimary||ev.button!==0)return;
    suppressClick=false;
    drag={id:ev.pointerId,x:ev.clientX,y:ev.clientY,left:board.scrollLeft,top:board.scrollTop};
  });
  board.addEventListener("pointermove",ev=>{
    if(drag?.id!==ev.pointerId)return;
    const dx=ev.clientX-drag.x,dy=ev.clientY-drag.y;
    if(!suppressClick){
      if(Math.hypot(dx,dy)<5)return;
      suppressClick=true;
      board.setPointerCapture(ev.pointerId);
      board.classList.add("dragging");
    }
    board.scrollTo(drag.left-dx,drag.top-dy);
  });
  function stopDrag(ev){
    if(drag?.id!==ev.pointerId)return;
    drag=null;board.classList.remove("dragging");
  }
  for(const name of ["pointerup","pointercancel","lostpointercapture"])window.addEventListener(name,stopDrag);
  board.addEventListener("click",ev=>{
    if(suppressClick&&ev.detail){ev.preventDefault();ev.stopImmediatePropagation();}
  },true);
  board.addEventListener("wheel",ev=>{
    if(!ev.deltaY||ev.defaultPrevented)return;
    ev.preventDefault();
    const r=board.getBoundingClientRect(),x=ev.clientX-r.left-board.clientLeft,y=ev.clientY-r.top-board.clientTop;
    const units=ev.deltaMode===1?16:ev.deltaMode===2?board.clientHeight:1;
    camera(zoom*Math.pow(1.24,-clamp(ev.deltaY*units,-240,240)/100),point(x,y),x,y);
  },{passive:false});
  let priorW=0,priorH=0;
  if(window.ResizeObserver)new ResizeObserver(()=>{
    const w=board.clientWidth,h=board.clientHeight;
    if(w&&h&&(w!==priorW||h!==priorH))camera(zoom,[board.scrollLeft/zoom,board.scrollTop/zoom]);
    priorW=w;priorH=h;
  }).observe(board);
  let marked=[];
  return {
    set(id){
      if(!Object.hasOwn(people,id))return;
      root=id;marked=[];paint();
    },
    mark(id){
      for(const node of marked){node.classList.remove("is-focus");node.setAttribute("aria-expanded","false");}
      marked=cards.get(id)||[];
      for(const node of marked){node.classList.add("is-focus");node.setAttribute("aria-expanded","true");}
    },
    card(id){return cards.get(id)?.[0];}
  };
}

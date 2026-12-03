"""Exercise the actual board wheel listener and camera without browser dependencies."""
import shutil
import subprocess
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("node"), "Node required for board interaction")
class BoardWheelTests(unittest.TestCase):
    def test_wheel_zoom_stays_anchored_and_leaves_other_controls_alone(self):
        template = (Path(__file__).resolve().parents[1] / "scripts/tree.html").read_text(encoding="utf-8")
        self.assertNotIn("Стрелка указывает на ребёнка", template)
        camera = template[template.index("const bound="):template.index("function graph()")]
        handler = template[template.index('stage.addEventListener("wheel"'):template.index('stage.addEventListener("keydown"')]
        js = r"""
const assert=require("node:assert/strict");
const stage={clientWidth:846,clientHeight:574,clientTop:1,clientLeft:1,
  scrollLeft:500,scrollTop:300,getBoundingClientRect:()=>({left:75,top:111}),
  addEventListener(type,fn,opts){assert.equal(type,"wheel");assert.equal(opts.passive,false);this.wheel=fn;}
};
const space={style:{}},world={style:{}},scale={},el=id=>{assert.equal(id,"scale");return scale;};
const diagram={w:2700,h:1800};let zoom=1;
CAMERA
HANDLER
function scroll(dy,{deltaMode=0,prevented=false,target=null,ctrlKey=false,metaKey=false}={}){
  const e={clientX:260,clientY:310,deltaY:dy,deltaMode,
    defaultPrevented:prevented,target:{closest:()=>target},ctrlKey,metaKey,
    calls:0,preventDefault(){this.calls++;}};
  stage.wheel(e);return e.calls;
}
function anchor(){
  return [(stage.scrollLeft+260-75-stage.clientLeft-stage.clientWidth/2)/zoom,
          (stage.scrollTop+310-111-stage.clientTop-stage.clientHeight/2)/zoom];
}
const start=anchor();
assert.equal(scroll(-100),1);
assert.equal(zoom,1.22);assert.equal(scale.textContent,"122%");
assert(anchor().every((p,i)=>Math.abs(p-start[i])<1e-10));
assert.equal(scroll(100),1);assert.equal(zoom,1);
assert(anchor().every((p,i)=>Math.abs(p-start[i])<1e-10));
assert.equal(scroll(-3,{deltaMode:1}),1);assert(Math.abs(zoom-1.22**.48)<1e-12);
assert.equal(scroll(-1,{deltaMode:2,ctrlKey:true}),1);assert(zoom>1.5&&zoom<2);
const before=zoom;
assert.equal(scroll(0),0);assert.equal(scroll(100,{prevented:true}),0);
assert.equal(scroll(100,{target:{nodeName:"INPUT"}}),0);
assert.equal(zoom,before);
assert.equal(scroll(-10000,{metaKey:true}),1);assert.equal(zoom,2.4);
"""
        subprocess.run(["node", "-"], input=js.replace("CAMERA", camera).replace("HANDLER", handler),
                       text=True, check=True)

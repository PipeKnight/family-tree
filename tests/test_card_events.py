"""Rendering tests for independently documented death and burial events."""
import shutil
import subprocess
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("node"), "Node required for card UI tests")
class CardEventTests(unittest.TestCase):
    def test_family_history_is_shared_by_both_cards_and_not_shown_for_masked_people(self):
        template = (Path(__file__).resolve().parents[1] / "scripts/tree.html").read_text(encoding="utf-8")
        self.assertIn("appendFamilyHistory(section,p);", template)
        self.assertIn("appendFamilyHistory(content,p);", template)
        funcs = template[template.index("function appendFamilyHistory"):template.index("function fullProfile")]
        js = r"""
const assert=require("node:assert/strict");
const create=(tag,text,klass)=>({tag,text,klass,children:[],
  append(...nodes){this.children.push(...nodes)},setAttribute(key,value){this[key]=value}});
FUNCTIONS
const host=create("div"), history={paragraphs:["Первый брак","Второй брак"],source:"https://example.com/record"};
appendFamilyHistory(host,{masked:true,familyHistory:history});
appendFamilyHistory(host,{});
assert.equal(host.children.length,0);
appendFamilyHistory(host,{familyHistory:history});
const [section]=host.children;
assert.equal(section.klass,"family-history");
assert.deepEqual(section.children.map(node=>node.text),[
  "История семьи","Первый брак","Второй брак","Выписки из метрик ГАКО"]);
assert.equal(section.children[3].href,history.source);
appendFamilyHistory(host,{familyHistory:{...history,sourceLabel:"Энергостроитель",additionalSources:[{sourceLabel:"Ещё",source:"https://example.com/2"}]}});
assert.equal(host.children[1].children[3].text,"Энергостроитель");
assert.equal(host.children[1].children[3].href,history.source);
assert.equal(host.children[1].children[4].href,"https://example.com/2");
assert.equal(host.children[1].children[4].text,"Ещё");
"""
        subprocess.run(["node", "-"], input=js.replace("FUNCTIONS", funcs), text=True, check=True)

    def test_death_and_burial_do_not_substitute_for_each_other(self):
        template = (Path(__file__).resolve().parents[1] / "scripts/tree.html").read_text(encoding="utf-8")
        # Use the same event rendering shared by the tree detail and list profile.
        funcs = template[template.index("const russianMonths"):template.index("const ids =")]
        js = r"""
const assert=require("node:assert/strict");
const create=(tag,textContent)=>({tag,textContent});
FUNCTIONS
const known={birth:{date:"1935",place:"Село"},death:{date:"",place:"Астрахань"},deathRecorded:true};
function rows(person) {
  const values=[];eventRows({append(node){values.push(node.textContent);}},person);return values;
}
assert.deepEqual(rows(known),["Рождение: 1935 · Село","Смерть: Астрахань"]);
const cemetery={date:"7 NOV 2020",place:"Москва, кладбище"};
assert.deepEqual(rows({...known,burial:cemetery}),["Рождение: 1935 · Село","Смерть: Астрахань","Захоронение: 7 ноября 2020 · Москва, кладбище"]);
assert.deepEqual(rows({...known,burial:{date:"",place:cemetery.place}}).slice(-1),["Захоронение: Москва, кладбище"]);
assert.deepEqual(rows({...known,burial:{date:"NOV 2020",place:""}}).slice(-1),["Захоронение: ноябрь 2020"]);
assert.deepEqual(rows({...known,burial:{date:"",place:""}}),rows(known));
const burialOnly={birth:{date:"",place:""},death:{date:"",place:""},burial:cemetery};
assert.deepEqual(rows(burialOnly),["Захоронение: 7 ноября 2020 · Москва, кладбище"]);
assert.deepEqual(rows({...known,death:{date:"",place:""}}).slice(-1),["Смерть: дата неизвестна"]);
assert.deepEqual(rows({...known,burial:cemetery,masked:true}),[]);
assert.equal(boardLifeSpan({...known,burial:cemetery}),"1935 - н/д");
assert(!lifeEvents({...known,burial:cemetery}).some(e=>e.label==="Захоронение"));
"""
        subprocess.run(["node", "-"], input=js.replace("FUNCTIONS", funcs), text=True, check=True)

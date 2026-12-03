const {test} = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const {chromium} = require("playwright-core");
const zip = require("../site/mindmap-zip.js");
require("../site/mindmap.js");
require("../site/conversation-map.js");

function prepare(...lines) {
  return ZuConversation.prepare(lines.map((text,start)=>({text,start,end:start+1})));
}

const friday = "Согласовали встречу в пятницу.";
const tuesday = "Согласовали встречу во вторник.";

test("Отрицание отмены и переноса сохраняет договорённость", () => {
  for (const change of ["Встречу не отменили.", "Встреча не была отменена.", "Встречу не перенесли.", "Переносить не будем."]) {
    assert.deepEqual(prepare(friday,change).map(r=>r.kind),["decisions","speech"],change);
  }
});

test("Поправка относится к исходному дню, даже если назван новый срок", () => {
  const cancelled = prepare(friday,tuesday,"Встречу во вторник отменили.");
  assert.deepEqual(cancelled.map(r=>r.kind),["decisions","superseded","changes"]);
  assert.deepEqual(cancelled[2].references,[cancelled[1]]);
  const moved = prepare(friday,tuesday,"Встречу перенесли со вторника на пятницу.");
  assert.deepEqual(moved.map(r=>r.kind),["decisions","superseded","changes"]);
  assert.deepEqual(prepare(friday,"Встречу перенесли на вторник.").map(r=>r.kind),["superseded","changes"]);
});

test("Отмена видна в закладке, копии, Markdown и XMind", async t => {
  const browser = await chromium.launch({executablePath:process.env.CHROME_BIN || undefined});
  t.after(()=>browser.close());
  const page = await browser.newPage();
  for (const file of ["mindmap-zip.js","mindmap.js","conversation-map.js"]) {
    await page.addScriptTag({path:path.join(__dirname,"../site",file)});
  }
  const data = await page.evaluate(text=>{
    const host = document.createElement("div");
    document.body.append(host);
    const result = {};
    Object.defineProperty(navigator,"clipboard",{value:{writeText:value=>{result.copy=value;}}});
    ZuConversation.mount(host,{
      key:"meeting",title:"Встреча",pins:[0],play:()=>{},
      segments:[{start:0,end:1,text},{start:2,end:3,text:"Встречу в пятницу отменили."}],
      onFile(name,mime,bytes) {
        if (name.endsWith(".md")) result.md=new TextDecoder().decode(bytes);
        else result.xmind=Array.from(bytes);
      }
    });
    result.label=host.querySelector('[data-group="pinned"] .zu-map-listen').getAttribute("aria-label");
    for (const button of host.querySelectorAll(".zu-map-tools button")) button.click();
    return result;
  },friday);
  const expected=friday+" (Отменённое решение)";
  assert.ok(data.label.includes(expected));
  assert.ok(data.copy.includes(expected));
  assert.ok(data.md.includes(expected));
  const sheet=zip.strFromU8(zip.unzipSync(Uint8Array.from(data.xmind))["content.json"]);
  assert.ok(sheet.includes(expected));
});

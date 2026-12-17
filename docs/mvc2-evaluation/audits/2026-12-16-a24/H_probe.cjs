"use strict";
// Run at repo root. All routes fulfilled from disk or memory. No server or stored audio.
const fs=require("node:fs"), crypto=require("node:crypto"), {execFileSync}=require("node:child_process");
const {chromium}=require("playwright");
const base="vc_eval/workbench/", dir=base+"static/";
const files=["index.html","style.css","listening.css","dry.js","timeline.js","transport.js","acoustic.js","listening.js","app.js"];
const paths=files.map(f=>dir+f).concat(["acoustic_params","events","acoustic","acoustic_jobs","service"].map(f=>base+"listening/"+f+".py"));
const hash=crypto.createHash("sha256");
for(const path of paths) hash.update(path+"\0").update(fs.readFileSync(path));
console.log("page+dependencies",hash.digest("hex"),process.version);
const changed=["diff --name-only e0713e1","ls-files -o --exclude-standard"].flatMap(cmd=>execFileSync("git",[...cmd.split(" "),"-z","--",".",":(exclude)docs/mvc2-evaluation/audits"]).toString().split("\0").filter(Boolean)).sort();
const work=crypto.createHash("sha256");
for(const f of changed){
 if(!/\.(md|py|js|cjs|css|html|yaml)$/.test(f))throw Error("Unexpected file type");
 work.update(f+"\0").update(fs.readFileSync(f));
}
console.log("diff + untracked excluding audits",changed.length,work.digest("hex"));
const schema=JSON.parse(execFileSync(".venv/Scripts/python.exe",["-B","-c","import json,runpy;print(json.dumps(runpy.run_path('vc_eval/workbench/listening/acoustic_params.py')['SCHEMA']))"]));
const hiss=JSON.parse(execFileSync(".venv/Scripts/python.exe",["-B","-"],{input:`import json, numpy as np
from vc_eval.workbench.listening.events import candidates, compare_texture
def profile(v):
    one=np.ones(700)
    return dict(hiss=v,period=one*.8,modulation=one*.2,rms=one*.1,tonal=one*.3,valid=one.astype(bool))
def check(a):
    x=np.zeros(700)
    x[200:207]=a
    out=profile(x)
    r,=candidates(out,kinds=["hiss"])
    r.update(origin="unknown",high=None)
    assert compare_texture(r,out,profile(np.full(700,.08)),[4000,4140])
    return r
print(json.dumps([check([.17,.06,.17,.06,.06,.17,.17]),check([.17]*7)]))`}));
console.log("hiss pair",hiss.map(r=>[r.origin,r.evidence]));
const wav=Buffer.alloc(44+48000*2*14);
wav.write("RIFF");wav.writeUInt32LE(wav.length-8,4);wav.write("WAVEfmt ",8);
[16,0,1,1,48000,0,30464,1,2,16].forEach((v,i)=>wav.writeUInt16LE(v,16+i*2));
wav.write("data",36);wav.writeUInt32LE(wav.length-44,40);
const row=(kind,start,level,end=null,extra={})=>({kind,id:kind+"-"+start,track:"output",start,end,level,confidence:["高","中","低"][level],dry:[start,end],source:"fixture",evidence:{jump_st:5,peak_ratio_db:21,change_db:15},...extra});
const example=[row("click",5000,0),row("pitch",7500,2),row("level",10000,1)];
const weak=row("rough",6500,2,6620,{origin:"unknown",dry:null,confidence:"低",high:{track:"output",start:5000,end:6120,output_start:5000,output_end:6120,median_hz:520},evidence:{weak_transition:true,voiced:3,frames:6,swing_db:20,period:.7,modulation:.15,strength:.2}});
const track={duration:14000,step:20,pitch:Array(700).fill(220),level:Array(700).fill(-15)};
const jobs=["A","B","C","D","E","F"].map(id=>({id,state:"done",spec:{source:id,title:id,voice:id},result:{dry_sha:"a".repeat(64),output_sha:"b".repeat(64),length:14,seconds:14}}));
const run={id:"demo",name:"H",config:{scene:"speech"},jobs};
(async()=>{
 const browser=await chromium.launch({channel:"chrome",args:["--mute-audio","--disable-background-networking","--host-resolver-rules=MAP * ~NOTFOUND"]});
 try{
 const p=await browser.newPage({offline:true,viewport:{width:1280,height:720},serviceWorkers:"block"});
 const errors=[];p.on("pageerror",e=>errors.push(e.message));p.setDefaultTimeout(6000);
 console.log("chrome",browser.version());
 let stale=false,finishC,finishD,seenD,waitD=new Promise(r=>seenD=r),firstC=true,requests=[];
 const expired={status:400,json:{error:"报告版本已过期，请刷新"}};
 await p.route("**/*",async r=>{
  const path=new URL(r.request().url()).pathname.slice(1)||"index.html";
  if(files.includes(path))return r.fulfill({path:dir+path});
  const b=r.request().postDataJSON()||{}, send=json=>r.fulfill({json});
  if(path==="api/dry/detail")return send(run);
  if(path==="api/listening/state")return send({payload:{},revision:1,reviewIndex:true,acousticSchema:schema});
  if(["api/dry/audio","api/listening/preview"].includes(path))return r.fulfill({body:wav,contentType:"audio/wav"});
  if(path==="api/listening/analysis")return send({...b,state:"ready",data:{tracks:[{ms:14000},{ms:14000}],mapping:{segments:b.job!=="B"?[[[0,0],[14000,14000]]]:[[[0,0],[4000,4000]],[[6000,6000],[14000,14000]]],offset:0,confidence:.9}}});
  if(path!=="api/listening/acoustic")return r.abort();
  requests.push([b.op,b.job]);
  if(b.op==="index")return send({items:{}});
  if(b.op==="validate"||b.op==="cancel")return send({});
  if(stale && b.job==="A")return r.fulfill(expired);
  if(b.op==="start")return send({token:"test"});
  if(b.op==="status"){await new Promise(res=>finishC=res);return send({state:"done"});}
  if(b.job==="D"){seenD();await new Promise(res=>finishD=res);return r.fulfill(expired);}
  const config={...b.config,values:{...schema.presets[b.config.preset],...b.config.overrides}};
  const preliminary=b.job==="C" && firstC; if(preliminary)firstC=false;
  const events=b.job==="A"?config.preset==="balanced"?example:[row("level",13000,1)]:
   b.job==="F"?[hiss[0]]:b.job==="B"?[weak]:b.job==="E"?[row("click",7000,0,7010),row("level",7000,1),row("pitch",7000,2,7020)]:preliminary?[row("click",5000,0,5010,{dry:null,coverage:"truncated"})]:[];
  const coverage=b.job==="B"?{dual:"partial",mapped_ms:12000}:{dual:"complete",mapped_ms:14000};
  return send({tracks:{dry:track,output:b.job==="B"?{...track,pitch:track.pitch.map((v,i)=>i>=250&&i<306?520:i>=325&&i<328?null:v)}:track},missing:preliminary?["events"]:[],basic:{clicks:{coverage:b.job==="C"?"truncated":"complete",events:b.job==="C"?[{start:5,end:5.01,peak_ratio_db:21}]:events.filter(x=>x.kind==="click")}},review:{preliminary,events,coverage,config}});
 });
 const click=s=>p.locator(s).first().click(), go=k=>click("[data-l="+k+"]");
 const wait=(s,t)=>p.waitForFunction(([s,t])=>document.querySelector(s)?.textContent.includes(t),[s,t]);
 const show=async(label,...sels)=>console.log(label,await p.evaluate(ss=>ss.map(s=>Array.from(document.querySelectorAll(s),e=>e.innerText)),sels));
 const select=async id=>{await go("queue");await click("[data-job="+id+"]");await wait("#listen-title",id);};
 const item="#r-list > button",play="[data-l=play]";
 await p.goto("https://h.invalid/#listen/demo/A");
 await wait("#r-count","2 段");
 await show("default",item);await click("#r-reference");await show("expanded",item);
 await click(item);await wait(play,"暂停");console.log("union",await p.locator("#a-plots svg").count());
 await click("#r-reference");await show("fold",item,"#r-hint");console.log("lookups",requests);
 await click(item); await wait(play,"暂停");await go("repeat");
 await click("#a-params summary");await p.selectOption("#a-preset","sensitive");await p.fill("#a-param-click","5");await click("#a-apply");await wait("#a-active","自定义");
 await show("recomputed","#a-values",item,"#r-hint");await click("#a-params summary");
 await select("B");await wait("#r-count","0 段");await show("only reference","#listen-note","#r-list","#r-reference",play);
 await click("#r-reference");await click(item);await wait(play,"暂停");await show("weak","#r-detail");await p.locator("#a-plots").hover({position:{x:Math.round((await p.locator("#a-plots").boundingBox()).width*5/14),y:20}});await p.waitForTimeout(150);await show("hover","#a-read");await click(".review-high");await wait("#r-hint","前置");await wait(play,"播放");await show("high stopped","#clock","#r-hint","#a-read");
 await click("#r-reference");await select("A");await wait("#r-count","1 段");await click("#a-params summary");await p.selectOption("#a-preset","balanced");await click("#a-apply");await wait("#a-active","均衡");
 await select("C");await wait("#r-coverage","等待补算");await click(item);await wait(play,"暂停");if(!finishC)throw Error("status pending");finishC();await wait("#r-count","0 段");
 await show("retired","#r-list","#r-detail","#r-hint","#listen-note");
 await select("F");await wait("#r-count","1 段");await click(item);await show("hiss","#r-detail");
 await select("E");await wait("#r-count","2 处");
 const marker=async()=>{await p.waitForTimeout(220);return p.locator("canvas").evaluate(c=>{
  const g=c.getContext("2d");return [c.width,c.height,...g.getImageData(Math.ceil(c.width/2)+1,Math.ceil(c.height/2)+24,1,1).data];
 })};
 await show("coincident",item);console.log("default color",await marker());
 await p.selectOption("#r-level","0");console.log("priority only",await marker());
 await p.selectOption("#r-level","all");console.log("with ref",await marker());await p.selectOption("#r-level","");
 await p.evaluate(()=>{const play=HTMLMediaElement.prototype.play;HTMLMediaElement.prototype.play=function(){HTMLMediaElement.prototype.play=play;return new Promise((res,rej)=>window.rejectOld=()=>rej(Error("blocked")));};});
 await click(item);await p.waitForFunction(()=>!!window.rejectOld);await click("#r-list summary");await click("#r-list details button");await wait(play,"暂停");
 await p.evaluate(()=>window.rejectOld());await p.waitForTimeout(160);await show("late play rejection",play,"#listen-alert","#clock");
 await select("D");await waitD;await select("A");await wait("#r-count","2 段");await click(item);await wait(play,"暂停");finishD();await p.waitForTimeout(200);
 await show("late D","#listen-title","#clock",play,"#listen-alert");
 await go("queue");await p.check("[data-acoustic=A]");await go("close");await click("#a-more summary");
 stale=true;await click("#a-batch");await wait("#a-count","已过期");
 await show("stale batch","#a-count","#clock",play,"#a-state");console.log("enabled",await p.isEnabled(play),await p.isEnabled("[data-l=clip-output]"));
 await p.evaluate(()=>{HTMLAnchorElement.prototype.click=function(){window.clipName=this.download;};});
 await click("[data-l=clip-output]");console.log("prevented download",await p.evaluate(()=>window.clipName));
 await click("#r-list > button:last-of-type");await wait("#r-hint","0:08");await wait(play,"暂停");await wait("#clock","0:08.");await show("replay","#clock",play);
 if(!await p.isVisible("#a-preset"))await click("#a-params summary");await p.selectOption("#a-preset","conservative");await click("#a-apply");await wait("#listen-alert","过期");
 console.log("stale current enabled",await p.isEnabled(play),await p.isEnabled("[data-l=clip-output]"),"errors",errors);
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});


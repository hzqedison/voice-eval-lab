"use strict";
// From repo root. NODE_PATH may point at an existing offline Playwright installation.
const { chromium } = require("playwright");
const { spawn, execFileSync } = require("node:child_process");
const { createInterface } = require("node:readline");
const { createHash } = require("node:crypto");
const { readFileSync } = require("node:fs");
const assert = require("node:assert/strict");
const path = require("node:path");
const hash = b => createHash("sha256").update(b).digest("hex");
function fingerprint() {
  const names = args => execFileSync("git", [...args, "-z", "--", ".", ":(exclude)docs/mvc2-evaluation/audits"])
    .toString().split("\0").filter(Boolean);
  const paths = [...names(["diff","--name-only","e0713e1"]), ...names(["ls-files","--others","--exclude-standard"])].sort();
  console.log("tree", paths.length, hash(paths.map(f => f+"\0"+hash(readFileSync(f))).join("\n")));
}
const setup = String.raw`
import sys, threading, logging
sys.path.insert(0,"tests")
from test_listening import *
from vc_eval.workbench.server import serve, Handler
Handler.log_message=lambda *args:None
logging.disable(logging.WARNING) # expected negative cases
with tempfile.TemporaryDirectory() as t:
    root=Path(t)
    (root/"input").mkdir()
    db=Store(root/"home",root/"input")
    try:
        dry=DryRuns(db,Mock(),Mock())
        a,b=seed(dry,4,2)
        assert a["output_sha"]==b["output_sha"] and a["dry_sha"]==b["dry_sha"]
        target=dry.home/a["job"]/"output.mp3"
        old=target.read_bytes()
        buf=io.BytesIO()
        sf.write(buf,0.25*np.sin(2*np.pi*419*np.arange(4*48000)/48000),48000,format="MP3")
        new=buf.getvalue()
        def pcm(data):
            x,sr=sf.read(io.BytesIO(data),dtype="float32")
            return digest(x[sr:2*sr].tobytes())
        result=db.query("select result from dry_jobs where id=?",a["job"])[0]["result"]
        changed=encode(dict(json.loads(result),output_sha=digest(new)))
        with serve(db,0,dry) as web:
            threading.Thread(target=web.serve_forever,daemon=True).start()
            print(json.dumps([web.server_port,a,b,pcm(old),pcm(new)]),flush=True)
            try:
                for line in sys.stdin:
                    mode=line.strip()
                    assert mode in ("file","report","both","reset")
                    target.write_bytes(new if mode in ("file","both") else old)
                    with db.lock, db.conn as conn:
                        conn.execute("update dry_jobs set result=? where id=?",
                                     (changed if mode in ("report","both") else result,a["job"]))
                    print(mode,flush=True)
            finally:
                web.shutdown()
    finally:
        db.close()
assert not root.exists()
`;
async function run() {
  fingerprint();
  const child = spawn(path.resolve(".venv/Scripts/python.exe"), ["-B","-X","utf8","-c",setup],
      {stdio:["pipe","pipe","inherit"],windowsHide:true});
  const closed = new Promise(resolve => child.once("close",resolve));
  const lines = createInterface({input:child.stdout})[Symbol.asyncIterator]();
  async function change(mode) {
    child.stdin.write(mode+"\n");
    assert.equal((await lines.next()).value,mode);
  }
  let browser;
  try {
    const [port,a,b,oldPCM,newPCM] = JSON.parse((await lines.next()).value);
    assert.notEqual(oldPCM,newPCM);
    const origin = "http://127.0.0.1:"+port;
    browser = await chromium.launch({channel:"chrome",args:["--mute-audio","--disable-background-networking",
      "--no-proxy-server","--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"]});
    console.log("Chrome",browser.version(),"Playwright",require("playwright/package.json").version, {oldPCM,newPCM});
    const ctx = await browser.newContext({serviceWorkers:"block"});
    const errors=[];
    await ctx.route("**/*",r => r.request().url().startsWith(origin+"/") ? r.continue() : r.abort());
    await ctx.addInitScript(() => {
      const NativeAudio=window.Audio;
      window.audios=[];
      window.Audio=class extends NativeAudio {
        constructor(...args){super(...args);window.audios.push(this);}
      };
    });
    for(const mode of ["file","report","both","poll","readback","token","other","late","config"]) {
      await change("reset");
      const p=await ctx.newPage();
      p.setDefaultTimeout(30000);
      const log=[];
      let armed=false, released, arrived, changed=false;
      const gate=new Promise(r=>released=r), held=new Promise(r=>arrived=r);
      p.on("pageerror",e=>errors.push(e.message));
      p.on("response",async r=>{
        if(!r.url().endsWith("/acoustic"))return;
        const body=r.request().postDataJSON();
        const data=await r.json().catch(()=>({}));
        log.push([body.job===a.job?"A":body.job===b.job?"B":"-",body.op,r.status(),data.state||data.error||"",data.errors]);
      });
      await p.route("**/api/listening/acoustic",async r=>{
        const req=r.request().postDataJSON();
        if(armed && mode==="late" && req.op==="start" && req.job===a.job) {
          arrived(); await gate;
        }
        if(armed && !changed && req.job===a.job &&
          ((mode==="poll" && req.op==="status") || (mode==="readback" && req.op==="lookup" && req.end===1))){
          changed=true;
          await change(mode==="poll"?"report":"file");
        }
        // Only these two controls alter one REQUEST field. Responses are always from serve().
        if(armed && mode==="token" && req.op==="status") req.token="0".repeat(32);
        else if(armed && mode==="config" && req.op==="lookup") req.config.version="old";
        else return r.continue();
        return r.continue({postData:JSON.stringify(req)});
      });
      const go=k=>p.click("[data-l="+k+"]");
      const wait=(s,v)=>p.waitForFunction(([k,t])=>document.querySelector(k)?.textContent.includes(t),[s,v]);
      const ready=async()=>{
        await p.waitForSelector('#a-state[data-ready="yes"]');
        await p.waitForFunction(()=>document.querySelector("#base-status").textContent==="" &&
          Number(document.querySelector("#scrub").max)>=3999);
      };
      const select=async()=>{
        await p.selectOption("#alignment","raw");
        await go("output");
        for(const [ms,edge] of [[1000,"start"],[2000,"end"]]){
          await p.evaluate(x=>{
            const s=document.querySelector("#scrub");
            s.value=x;s.dispatchEvent(new Event("change"));
          },ms);
          await p.waitForFunction(x=>Math.abs(audios.at(-1).currentTime*1000-x)<1,ms);
          await go(edge);
        }
        await p.waitForSelector("[data-l=clip-output]:enabled");
      };
      const snapshot=()=>p.evaluate(()=>{
        const txt=s=>document.querySelector(s).textContent.trim();
        return {title:txt("#listen-title"),batch:txt("#a-count"),state:txt("#a-state"),
          alert:txt("#listen-alert"),selection:txt("#selection"),
          enabled:["play","clip-dry","clip-output"].map(k=>document.querySelector("[data-l="+k+"]").matches(":enabled")),
          sources:audios.filter(a=>a.src.startsWith("blob:")).length};
      });
      const apply=async()=>{
        await p.click("#a-params summary");
        await p.selectOption("#a-preset","sensitive");
        await p.click("#a-apply");
      };
      const current=mode==="other"?b:a;
      try {
        await p.goto(origin+"/#listen/"+current.run+"/"+current.job);
        await ready();
        await select();
        await go("queue");
        await p.check('[data-acoustic="'+a.job+'"]');
        if(mode==="both")await p.check('[data-acoustic="'+b.job+'"]');
        await go("close");
        await p.click("#a-more summary");
        log.length=0;
        armed=true;
        if(mode==="config"){
          await apply();
          await wait("#listen-alert","检测参数");
          console.log(mode,await snapshot(),log);
          continue;
        }
        if(!["token","poll","readback"].includes(mode))await change(["other","late"].includes(mode)?"report":mode);
        const loaded=await p.evaluate(()=>audios.at(-1).src);
        await p.click("#a-batch");
        if(mode==="late"){
          await Promise.race([held,p.waitForTimeout(2000).then(()=>false)]).then(v=>assert.notEqual(v,false));
          await go("queue");await p.click('[data-job="'+b.job+'"]');
          await wait("#listen-title","001.wav");await ready();await select();released();
        }
        await wait("#a-count","首 · 失败");
        const state=await snapshot();
        if(["poll","readback"].includes(mode))assert.ok(changed);
        console.log(mode,state,JSON.stringify(log));
        if(state.enabled.every(Boolean)){
          const [dl]=await Promise.all([p.waitForEvent("download"),go("clip-output")]);
          const wav=readFileSync(await dl.path());
          await dl.delete();
          const offset=wav.indexOf("data")+8;
          assert.equal(wav.length-offset,48000*4);
          const pcm=hash(wav.subarray(offset));
          await go("play");
          await p.waitForFunction(()=>!audios.at(-1).paused);
          const start=await p.evaluate(()=>audios.at(-1).currentTime);
          await p.waitForTimeout(350);
          const elapsed=await p.evaluate(t=>Math.round(1000*(audios.at(-1).currentTime-t)),start);
          const same=await p.evaluate(src=>audios.at(-1).src===src,loaded);
          console.log("download",pcm===oldPCM?"original":pcm===newPCM?"replacement":"unknown","same src",same,"media advance ms",elapsed);
          await go("play");
        }
        if(["file","report","both","poll","readback"].includes(mode) && state.enabled[0]){
          log.length=0;
          await apply();
          await wait("#listen-alert",["file","readback"].includes(mode)?"音频已变更":"报告版本已过期");
          console.log("current lookup",await snapshot(),JSON.stringify(log));
        }
      } catch(e){console.log("error",mode,await snapshot().catch(()=>null),log,errors);throw e;}
      finally {released();await p.close();}
    }
    assert.deepEqual(errors,[]);
    await ctx.close();
  } finally {
    child.stdin.end();
    try {await browser?.close();} finally {assert.equal(await closed,0);}
    console.log("server and temp workspace closed");
    fingerprint();
  }
}
run().catch(e=>{console.error(e);process.exitCode=1;});

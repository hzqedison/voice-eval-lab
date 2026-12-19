// Reuse the standard localhost-only test harness with three verified temporary pairs.
const fs = require("node:fs"), assert = require("node:assert/strict");
let harness=fs.readFileSync("tests/listening_fixture.cjs","utf8").replace("    db.close()",String.raw`    import psutil
    mem = psutil.Process().memory_info()
    with db.conn as con:
        rows,payload = con.execute("SELECT COUNT(*), SUM(length(CAST(payload AS BLOB))) FROM acoustic_cache").fetchone()
    print("server bytes rss/peak_ws, cache rows/bytes",mem.rss,getattr(mem,"peak_wset",None),rows,payload,
          file=sys.stderr,flush=True)
    db.close()`);
const first=harness.indexOf("    long=seed("), last=harness.indexOf("    with serve(",first);
assert(first>0 && last>first);
harness=harness.slice(0,first)+String.raw`
    import contextlib
    sys.path.insert(0,'docs/mvc2-evaluation/audits/2026-12-16-repairs')
    from windows import pairs
    with contextlib.redirect_stdout(io.StringIO()):
        inputs=list(pairs())
    group=seed(dry,3,3)
    for row,(saved,pair) in zip(group,inputs):
        for k,raw,ext in zip(('dry','output'),pair,('.wav','.mp3')):
            assert digest(raw)==saved[k+'_sha']
            (dry.home/row['job']/(k+ext)).write_bytes(raw)
            row[k+'_sha']=digest(raw)
        with db.conn as con:
            con.execute("UPDATE dry_jobs SET result=?,state='done' WHERE id=?",(encode(saved),row["job"]))
    long=group[-1]
`+harness.slice(last);
const tmp={};
new Function("require","module",harness)(require,tmp);
tmp.exports(async(p,url,long,group)=>{
  const outside=[],errors=[],cmd=[];
  p.setDefaultTimeout(60000);
  p.on("pageerror",e=>errors.push(e.message));
  await p.route("**/*",async r=>{
    const u=new URL(r.request().url());
    if (u.protocol.startsWith("http") && u.origin!==url){outside.push(u.protocol);return r.abort();}
    if(u.pathname.endsWith("/acoustic"))cmd.push(r.request().postDataJSON().op);
    await r.continue();
  });
  const go=k=>p.click("[data-l="+k+"]");
  const wait=text=>p.waitForFunction(t=>document.querySelector("#a-state")?.textContent.includes(t),text);
  async function open(r){
    await p.goto("about:blank");
    await p.goto(url+"/#listen/"+r.run+"/"+r.job);
    await p.waitForSelector("#a-state");
  }
  const usage=await p.context().newCDPSession(p);
  for (const [i,r] of group.entries()) {
    const t=Date.now();
    await open(r);
    if (!i){
      await p.waitForFunction(()=>document.querySelector("#a-action")?.textContent.includes("取消"));
      await p.click("#a-action");await wait("已取消");
      await p.click("#a-action");
    }
    await p.waitForFunction(()=>/已完成|已缓存/.test(document.querySelector("#a-state")?.textContent));
    const n=await p.textContent("#r-count");
    console.log("cold",i, Date.now()-t,n);
    if(i===2){
      await p.locator("#scrub").evaluate(el=>{el.value=60700;el.dispatchEvent(new Event("change"));});
      await p.waitForFunction(()=>document.querySelector("#clock").textContent.includes("1:00"));
      for(const k of ["dry","output"]){
        await go(k);await p.waitForFunction(t=>document.querySelector("#clock").textContent.includes(t),k==="dry"?"干声":"成品");
        console.log("seek",k,await p.textContent("#clock"));
      }
      await p.click("#a-pitch");
      await p.screenshot({path:"results/a24-repair-real.png"});
    }
    const start=Date.now();cmd.length=0;
    await open(r);await wait("已缓存");
    assert(!cmd.includes("start"));
    assert.equal(await p.textContent("#r-count"),n);
    console.log("warm",i, Date.now()-start, "JS heap",(await usage.send("Runtime.getHeapUsage")).usedSize);
  }
  assert.deepEqual(errors,[]);assert.deepEqual(outside,[]);
  console.log("external requests",outside.length);
}).catch(e=>{console.error(e);process.exitCode=1;});

"use strict";
const run = require("./listening_fixture.cjs");
const assert = require("node:assert/strict");

run(async (p,url,long,group) => {
  const errors = [];
  p.on("pageerror",e=>errors.push(e.message));
  p.setDefaultTimeout(10000);
  const go = k => p.click("[data-l="+k+"]");
  const wait = (selector,text) => p.waitForFunction(([s,v])=>document.querySelector(s)?.textContent.includes(v),[selector,text]);
  const seek = n => p.locator("#scrub").evaluate((el,v)=>{
    el.value = v;
    el.dispatchEvent(new Event("change"));
  },n);
  const choice = (start,kind,level) => ({start,end:null,kind,track:"output",id:kind+start,level,
    evidence:{jump_st:5,change_db:15,peak_ratio_db:21},confidence:"中",dry:[start,null]});
  const rows = [choice(5000,"click",0),choice(7500,"pitch",2),choice(10000,"level",1),choice(65000,"pitch",2)];
  let legacy = false, special = false, rejectConfig = true, core = false;
  const sound = {...choice(5000,"buzz",0),end:5300,origin:"added",
    high:{track:"output",start:550,end:4800,output_start:550,output_end:4800,peak_hz:505},
    evidence:{strength:.07,period:.67,modulation:.23,frequency:4110,dry_strength:.003}};
  await p.route("**/api/listening/acoustic",async r=>{
    const body = r.request().postDataJSON();
    if(body.op === "validate" && rejectConfig)
      return r.fulfill({status:400,json:{error:"检测参数格式或版本无效"}});
    if(body.op === "index") return r.fulfill({json:{items:{
      [group[6].job]:{count:1,coverage:{dual:"complete"}}
    }}});
    if(body.op !== "lookup") return r.continue();
    if(legacy && body.events) return r.fulfill({status:400,json:{error:"分析操作无效"}});
    const result = await (await r.fetch()).json();
    result.missing = [];
    if (!legacy) result.review = {events:body.job===long.job?rows:[choice(1800,"level",1)],coverage:{mapped_ms:4000,dual:"complete"}};
    if (special) result.review.events = [sound,choice(5000,"pitch",2),
      {...choice(16000,"hiss",1),origin:"unknown",dry:null,high:null,evidence:{strength:.2,period:.78,modulation:.25}}];
    if (core) result.review.events = [
      {...choice(5000,"intonation",0),end:5300,evidence:{shift:0,deviation:-10,valid_ms:300,rmse_st:9,window:[5,6]}},
      {...sound,kind:"rough",id:"rough5000",level:2,origin:"unknown",high:null,evidence:{...sound.evidence,weak_transition:true,
        voiced:3,frames:6,swing_db:24,cpps_db:9,hnr_db:6}}
    ];
    await r.fulfill({json:result});
  });
  await p.goto(url+"/#listen/"+long.run);
  await wait("#r-count","2 段 · 2 处");
  await p.click("#review > summary");
  await p.click("#a-pitch");
  await seek(13500);
  await go("start");
  await seek(14500);
  await go("end");
  await go("dry");
  await wait("#clock","干声");
  const before = await p.textContent("#selection");
  const position = await p.textContent("#clock");
  const items = p.locator("#r-list > .review-item");
  await items.first().click();
  await wait("#r-hint","0:03.000 – 0:07.000");
  await wait("[data-l=play]","暂停");
  assert.equal(await p.getAttribute("#a-pitch","aria-pressed"),"false");
  await p.click("#a-params summary");
  await p.selectOption("#a-preset","sensitive");
  await p.click("#a-apply");
  await wait("#a-warning","未更改");
  assert.equal(await p.isVisible("#r-detail"), true);
  assert.equal(await p.isEnabled("#controls"), true);
  rejectConfig = false;
  await p.click("#a-apply");
  await p.waitForSelector("#r-detail",{state:"hidden"});
  await wait("#r-count","2 段 · 2 处");
  await wait("#r-hint","0:03.000 – 0:07.000");
  await p.click("#a-params summary");
  await p.click("#r-reference");
  await wait("#r-count","2 段 · 4 处");
  assert.match(await p.textContent("#r-hint"),/0:07.000/);
  await items.first().click();
  await wait("#r-hint","0:03.000 – 0:12.000");
  await p.click("#r-list summary");
  await p.locator("#r-list details button").nth(1).click();
  await wait("#r-hint","0:05.500 – 0:09.500");
  await go("dry");
  await wait("#clock","干声");
  await go("output");
  await wait("#clock","成品");
  await go("repeat");
  await wait("#r-hint","循环");
  await p.selectOption("#speed","2.0");
  await p.waitForTimeout(2300);
  assert.match(await p.textContent("[data-l=play]"),/暂停/);
  await items.last().click();
  await wait("#r-hint","1:03.000 – 1:07.000");
  await wait("#clock","1:07.000");
  await wait("[data-l=play]","播放");
  await go("free");
  await wait("#clock",position);
  assert.equal(await p.textContent("#selection"),before);
  assert.equal(await p.getAttribute("#a-pitch","aria-pressed"),"true");
  await p.evaluate(()=>{
    const play=HTMLMediaElement.prototype.play;
    HTMLMediaElement.prototype.play=function(){
      HTMLMediaElement.prototype.play=play;
      return Promise.reject(Error("blocked"));
    };
  });
  await items.first().click();
  await wait("#listen-alert","重试");
  await go("play");
  await wait("[data-l=play]","暂停");
  await go("free");
  await p.goto(url+"/#listen/"+group[0].run);
  await wait("#r-count","1 段");
  await p.click("#review > summary");
  await p.check("#continuous");
  await items.first().click();
  await wait("[data-l=play]","暂停");
  await wait("[data-l=play]","播放");
  await p.waitForTimeout(250);
  assert.match(await p.textContent("#listen-title"),/000.wav/);
  await p.setViewportSize({width:390,height:844});
  assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await go("free");
  await go("queue");
  await wait('[data-job="'+group[6].job+'"] small',"有疑点");
  await go("close");

  // Resolve the mapping only after the review started. It applies on exit.
  let release;
  const hold = new Promise(resolve=>release=resolve);
  await p.route("**/api/listening/analysis",async r=>{
    const request = r.request().postDataJSON();
    if (request.part==="dynamic") return r.fulfill({json:{...request,state:"ready",
      data:{mapping:{offset:500,segments:[[[4000,4080],[7100,7180]]]}}}});
    const data = await (await r.fetch()).json();
    if(data.part==="base" && data.state==="ready") {
      await hold;
      data.data.mapping={offset:500,confidence:.9,segments:[[[0,500],[70500,71000]]]};
    }
    await r.fulfill({json:data});
  });
  await p.goto(url+"/#listen/"+long.run);
  await wait("#r-count","2 段");
  await p.click("#review > summary");
  await items.first().click();
  await wait("[data-l=play]","暂停");
  await go("play");
  release();
  await p.waitForFunction(()=>!document.querySelector("#base-status").textContent);
  assert.ok(await p.isDisabled("#alignment"));
  assert.match(await p.textContent("#map"),/锁定/);
  assert.match(await p.textContent("#selection-hint"),/未对齐/);
  await go("free");
  await wait("#map","500 ms");
  assert.ok(await p.isEnabled("#alignment"));
  await items.first().click();
  await wait("[data-l=play]","暂停");
  await go("forward");
  await go("forward");
  await wait("[data-l=play]","播放");
  await wait("#clock","0:07.000");

  await go("free");
  await p.click("#align-panel > summary");
  await p.selectOption("#alignment","dynamic");
  await wait("#map","音节");
  await items.first().click();
  await wait("#selection","0:07.080");
  await wait("[data-l=play]","暂停");
  await go("play");
  await go("forward");
  await wait("#clock","0:05.");
  const readMs = async () => {
    const m = (await p.textContent("#clock")).match(/0:(\d+)\.(\d+)/);
    return Number(m[1])*1000+Number(m[2]);
  };
  const at = await readMs();
  await go("dry");
  await wait("#clock","干声");
  assert.ok(Math.abs(await readMs()-at-80)<=1, "switch must use local anchor within a partially mapped range");
  await go("free");
  // Use a real shorter media element. The fixture is mono PCM16, 48 kHz.
  await p.route("**/api/dry/audio", async r=>{
    const response = await r.fetch();
    const buf = await response.body();
    const data = buf.indexOf("data");
    const size = 6 * 48000 * 2;
    const wav = buf.subarray(0,data + 8 + size);
    wav.writeUInt32LE(wav.length-8,4);
    wav.writeUInt32LE(size,data+4);
    await r.fulfill({body:wav, contentType:"audio/wav"});
  });
  await p.reload();
  await wait("#r-count","2 段");
  await p.click("#review > summary");
  await p.click("#align-panel > summary");
  await p.selectOption("#alignment","raw");
  await items.first().click();
  await wait("[data-l=play]","暂停");
  await go("forward");
  await p.waitForFunction(()=>document.querySelector("#clock").textContent.includes("0:06."));
  await go("dry");
  await wait("#clock","干声 0:06.000");
  await wait("[data-l=play]","播放");
  await p.unroute("**/api/dry/audio");
  special = true;
  await p.reload();
  await wait("#r-count","2 段 · 2 处");
  await p.click("#review > summary");
  await wait("#r-list","高音后");
  await p.selectOption("#r-kind","high");
  await wait("#r-count","1 段 · 1 处");
  await p.selectOption("#r-kind","");
  await items.first().click();
  await wait("#r-detail","疑似新增");
  await wait("#r-hint","0:03.000 – 0:07.300");
  assert.equal(await p.locator(".a-plot").count(),2);
  await p.click("#r-detail .review-high");
  await wait("#r-hint","0:00.550 – 0:04.800");
  await p.click("#r-detail .review-back");
  await wait("#r-hint","0:03.000 – 0:07.300");
  await p.click("#r-reference");
  await wait("#r-count","2 段 · 3 处");
  await p.click("#r-reference");
  await wait("#r-count","2 段 · 2 处");
  await items.last().click();
  await wait("#r-detail","来源待核实");
  assert.equal(await p.locator(".review-high").count(),0);
  await go("free");
  assert.equal(await p.locator(".a-plot").count(),1);
  sound.high = {...sound.high,track:"dry",start:650,end:4900};
  await p.reload();
  await wait("#r-list","高音后");
  await p.click("#review > summary");
  await items.first().click();
  await p.click("#r-detail .review-high");
  await wait("#clock","干声");
  await wait("#r-hint","0:00.650 – 0:04.900");
  await p.click("#r-detail .review-back");
  await wait("#clock","成品");
  await wait("#r-hint","0:03.000 – 0:07.300");
  await go("free");
  special = false;
  core = true;
  await p.reload();
  await wait("#r-list","音高持续偏低");
  await p.click("#review > summary");
  assert.doesNotMatch(await p.textContent("#r-list"),/沙哑/);
  await items.first().click();
  await wait("#r-detail","原报告 5–6 秒窗口");
  await p.click("#r-reference");
  await items.first().click();
  await wait("#r-detail","沙哑证据不足");
  await wait("#r-detail","局部 CPPS 9 dB");
  await go("free");
  core = false;
  legacy = true;
  await p.reload();
  await wait("#a-state","已缓存");
  assert.ok(await p.isEnabled("[data-l=play]"));
  assert.ok(await p.isHidden("#review"));
  assert.deepEqual(errors,[]);
}).catch(e=>{console.error(e);process.exitCode=1});

// Offline review rendering, including the actual waveform paint order.
"use strict";
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const path = require("node:path");

(async () => {
  const browser = await chromium.launch({channel:"chrome"});
  try {
    const page = await browser.newPage({offline:true, viewport:{width:390,height:844}});
    const asset = file => path.resolve(__dirname, "../vc_eval/workbench/static", file);
    await page.addStyleTag({path:asset("listening.css")});
    for (const file of ["timeline.js","acoustic.js"]) await page.addScriptTag({path:asset(file)});
    const result = await page.evaluate(() => {
      document.body.innerHTML = ReviewList.markup + "<canvas width=320 height=200></canvas>";
      document.querySelector("#review").open = true;
      const canvas = document.querySelector("canvas");
      const view = new Timeline.View(canvas, ["#112233","#334455"]);
      view.reset([4000,4000]);
      const list = new ReviewList({view, root:document, follow(){}});
      list.play = () => {};
      const row = (kind,level,evidence,extra={}) => ({kind,id:kind,start:2000,level,track:"output",evidence,...extra});
      const coverage = {dual:"complete",mapped_ms:4000,phase_warning:["dry","output"],
        intonation:{shift:12,reason:"octave_conflict",fit_ms:3200,valid_ms:3800}};
      const suppressed = [row("hiss",2,{same_kind:true,current_strength:.03,dry_strength:.08,
        reason:"reduced",support_ms:100},{start:900,end:1000,dry:[940,1040]})];
      const events = [
        row("click",0,{peak_ratio_db:21}),
        row("level",1,{change_db:-7}),
        row("extra_voicing",1,{rise_db:8},{origin:"unknown"}),
        row("rough",2,{same_kind:false,strength:.06,current_strength:.17,dry_strength:.08,
          contrast:.17,weak_transition:true,pitch_change_st:3,cluster:true,hnr_drop_db:2,cpps_drop_db:0},
          {origin:"unknown",confidence:"高",confidence_reason:"实测残余能量",origin_confidence:"低"}),
        row("crackle",1,{matched_pulses:2,possible_pulses:4,residual_min_samples:-9,
          residual_max_samples:0,pulse_ambiguity:"timing_uncertain"},{origin:"unknown"}),
        row("backing",2,{branch:"非周期帧能量",nonperiodic_ratio:.8,pause_db:1,bass_pct:.82,reverb:false}),
        row("intonation",2,{shift:12,clean_ms:0,valid_ms:150,deviation:4})
      ];
      list.update({coverage,events,suppressed});
      const pixel = () => {
        view.draw(1,0,[],{ranges:[]},null,list.visible);
        return [...canvas.getContext("2d").getImageData(161,123,1,1).data];
      };
      const pixels = [pixel()];
      list.get("reference").click();
      pixels.push(pixel());
      list.get("list").querySelector("button").click();
      const text = k => list.get(k).textContent;
      const snapshot = {pixels,caption:text("coverage"),detail:text("detail"),count:text("count"),
        suppressed:document.querySelector("#r-suppressed")?.textContent, menu:text("kind")};
      list.update({events:[row("intonation",0,{shift:5,stable:false})],
        coverage:{intonation:{stable:false,shift:5}}});
      list.get("list").querySelector("button").click();
      snapshot.unstable = text("coverage")+text("detail");
      list.update({events:[row("crackle",1,{}, {origin:"unknown"})],coverage:{intonation:{shift:2}}});
      list.get("list").querySelector("button").click();
      return {...snapshot,legacy:text("coverage")+text("detail"), cleared:!document.querySelector("#r-suppressed")};
    });
    const {pixels,caption,detail,suppressed,menu,count,unstable,legacy,cleared} = result;
    for (const pixel of pixels) assert.deepEqual(pixel,[179,43,55,255]);
    assert.equal(count,"1 段 · 7 处");
    assert.match(caption,/八度冲突/);
    assert.match(caption,/干声、成品.*相位/);
    for (const s of ["3200 ms","3800 ms"]) assert.ok(caption.includes(s),caption);
    assert.doesNotMatch(detail+caption+menu+unstable,/移调基准 (12|5)|停顿新增|音高持续偏高/);
    assert.match(suppressed,/0:00.900.*0:01.000.*0:00.940.*0:01.040.*减轻/);
    assert.match(suppressed,/同类.*是.*100 ms/);
    for (const s of ["检出置信度 高","实测残余能量","来源把握 低","同类支持 否","成品 17.0%",
      "干声 8.0%","校正差 17.0","弱过渡","簇","3 半音","HNR 下降 2","CPPS 下降 0","时间",
      "已匹配 2","可能匹配 4","-9","非周期帧能量","80.0%","1 dB","0.82%","强混响 否",
      "-7 dB","局部无干扰 0 ms","来源待核实"]) assert.ok(detail.includes(s),s+" in "+detail);
    assert.match(legacy,/移调基准 2/);
    assert.ok(cleared);
    assert.doesNotMatch(JSON.stringify(result),/NaN|undefined|null|Infinity/);
    console.log("Acoustic evidence and marker pixels OK",browser.version());
  } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1;});

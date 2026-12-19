const assert = require("node:assert/strict");
const { groupEvents } = require("../vc_eval/workbench/static/timeline.js");
const e = (start,end=null,level=0,track="output") => ({start,end,id:start+"-"+track,level,track,kind:"click"});
const items = [e(10000),e(5000),e(7500,null,2)];
const groups = (rows, reference=false) => groupEvents(rows, 30000, 2000, reference, "");
const bounds = rows => rows.map(({a,b})=>[a,b]);
assert.deepEqual(bounds(groups(items)), [[3000,7000],[8000,12000]]);
assert.deepEqual(bounds(groups(items,true)), [[3000,12000]]);
assert.deepEqual(bounds(groups([e(0),e(4000)])), [[0,2000],[2000,6000]]);
assert.deepEqual(bounds(groups([e(5000),e(8000),e(11000),e(12000)])), [[3000,13000],[10000,14000]]);
assert.deepEqual(bounds(groups([e(3000,16000),e(29999)])), [[1000,18000],[27999,30000]]);
assert.equal(groups([e(5000),e(5000,null,0,"dry")]).length,2);
assert.equal(groupEvents(items,30000,2000,true,"pitch").length,0);
console.log("A2 bounds, filtering, overlap cap and native axes OK");

// Within a partially mapped window, keep trusted edge anchors for switching
// in both directions. Missing edges still use the labelled estimate.
const {reviewRanges,span} = require("../vc_eval/workbench/static/timeline.js");
const windowFor = seg => reviewRanges(seg,span(1,3000,7000),[8000,8000],0,false);
const mappedEnd = windowFor([[[4000,4080],[7100,7180]]]);
assert.deepEqual(mappedEnd.ranges,[[3000,7080],[3000,7000]]);
assert.equal(mappedEnd.dashed[0],true);
assert.deepEqual(windowFor([[[2990,2910],[5000,4920]]]).ranges[0],[2920,7000]);
assert.deepEqual(windowFor([[[4000,4080],[6980,7060]]]).ranges[0],[3000,7070]);
assert.deepEqual(windowFor([[[4000,4080],[6000,6080]],[[6900,6980],[7300,7380]]]).ranges[0],[3000,7080]);
const lastAnchor = [[[4000,4080],[6940,7020]]];
const nearEnd = windowFor(lastAnchor).ranges[0];
assert.ok(nearEnd[1]>7020 && nearEnd[1]<=7080);
const {reviewPoint} = require("../vc_eval/workbench/static/timeline.js");
assert.equal(reviewPoint(lastAnchor,1,6940,0),7020);
assert.equal(reviewPoint(lastAnchor,0,7020,0),6940);
assert.equal(reviewPoint(lastAnchor,1,6960,0),7030);
assert.equal(reviewPoint(lastAnchor,1,2200,0),2200);
assert.equal(reviewPoint(lastAnchor,0,7030,0),6960);
for(const t of [3950,3999,4000,5100,6939,6940,6941,6970,6999]) {
  const dry = reviewPoint(lastAnchor,1,t,0);
  assert.ok(dry<nearEnd[1]);
  assert.equal(reviewPoint(lastAnchor,0,dry,0),t);
}

const edgePoints = [4000,7900,10500].map(start=>({kind:"level",track:"output",id:"level-"+start,start,level:1}));
for (const duration of [12000.25,12000.5,12000.75]) {
  const groups = groupEvents(edgePoints,duration,2000,false,"");
  assert.equal(groups.length,duration>12000.5 ? 2 : 1);
}

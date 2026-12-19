const fs=require('node:fs');
const source=fs.readFileSync('docs/mvc2-evaluation/audits/2026-12-16-a24/N_probe.cjs','utf8')
  // Current-task batch completion now fetches the full result, not a 1 ms slice.
  .replace('req.op==="lookup" && req.end===1','req.op==="lookup"')
  .replace('await wait("#listen-alert","检测参数");','await wait("#a-state","检测参数");assert.ok((await snapshot()).enabled.every(Boolean));')
  .replace('console.log(mode,state,JSON.stringify(log));',`console.log(mode,state,JSON.stringify(log));
      if(["file","report","both","poll","readback"].includes(mode)){
        assert.deepEqual(state.enabled,[false,false,false],mode);
        assert.equal(state.sources,0);
        assert.equal(state.selection,"");
      } else assert.ok(state.enabled.every(Boolean),mode);`);
new Function("require",source)(require);

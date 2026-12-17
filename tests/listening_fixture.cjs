// Run with Playwright + Chrome. The fixture has no renderer, model, or user data.
const { chromium } = require("playwright");
const { spawn } = require("node:child_process");

const path = require("node:path");
const readline = require("node:readline");
const setup = String.raw`
import sys,threading
sys.path.insert(0,'tests')
from test_listening import *
from vc_eval.workbench.server import serve, Handler
Handler.log_message=lambda *a:None
with tempfile.TemporaryDirectory() as d:
    base=Path(d)
    (base/'input').mkdir()
    db=Store(base/'home',base/'input')
    dry=DryRuns(db,Mock(),Mock())
    long=seed(dry,71)[0]
    # Expected signal from the verified originals, independently of the browser.
    expected=[]
    for kind, start, duration in [("dry", 63960, 2), ("output", 64000, 2), ("output", 14040, 7)]:
        x, sr = sf.read(io.BytesIO(dry.audio(long["job"], kind, long[kind+"_sha"])),dtype="float32")
        first = int(start*sr/1000)
        expected.append(digest(x[first:first+duration*sr].tobytes()))
    long["clips"]=expected
    group=seed(dry,2,100)
    (dry.home/group[-1]['job']/'output.mp3').unlink()
    with serve(db,0,dry) as web:
        threading.Thread(target=web.serve_forever,daemon=True).start()
        print(json.dumps([web.server_port,long,group]),flush=True)
        sys.stdin.readline()
        web.shutdown()
    db.close()
`;
module.exports = async function run(check) {
  const server = spawn(
    process.env.PYTHON ||
      path.resolve(process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python"),
    ["-c", setup],
    { stdio: ["pipe", "pipe", "inherit"] }
  );
  let browser;
  try {
    const [line] = await readline
      .createInterface({ input: server.stdout })
      [Symbol.asyncIterator]()
      .next()
      .then((x) => [x.value]);
    const [port, long, group] = JSON.parse(line);
    browser = await chromium.launch({ channel: "chrome", args: ["--mute-audio"] });
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 720 } });
    const p = await ctx.newPage();
    await check(p, "http://127.0.0.1:" + port, long, group);
    console.log("Browser OK", browser.version());
  } finally {
    server.stdin.end("\n");
    await browser?.close();
  }
};
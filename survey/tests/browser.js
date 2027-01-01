const assert = require("node:assert");
const fs = require("node:fs");
const [port, base, jwt, shot] = process.argv.slice(2);

(async () => {
  const target = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find((t) => t.type === "page");
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((r) => (ws.onopen = r));
  let id = 0;
  const waiting = new Map(), problems = [];
  ws.onmessage = (m) => {
    const msg = JSON.parse(m.data);
    if (msg.id) waiting.get(msg.id)(msg);
    if (msg.method === "Runtime.exceptionThrown") problems.push(msg.params.exceptionDetails.text);
    if (msg.method === "Log.entryAdded" && msg.params.entry.level === "error") problems.push(msg.params.entry.text);
    if (msg.method === "Page.javascriptDialogOpening") send("Page.handleJavaScriptDialog", { accept: true });
  };
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    waiting.set(++id, (msg) => (msg.error ? reject(new Error(method + ": " + msg.error.message)) : resolve(msg.result)));
    ws.send(JSON.stringify({ id, method, params }));
  });
  const run = async (expression) => {
    const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true, userGesture: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception.description);
    return r.result.value;
  };
  const until = async (expression) => {
    for (let i = 0; i < 100; i++) {
      if (await run(expression)) return;
      await new Promise((r) => setTimeout(r, 100));
    }
    throw new Error("timed out: " + expression);
  };
  const text = (sel) => run(`document.querySelector('${sel}').textContent`);
  const click = (sel) => run(`document.querySelector('${sel}').click()`);
  const orient = () => run(`window.dispatchEvent(new DeviceOrientationEvent('deviceorientationabsolute',
    {alpha: 270, beta: 92, gamma: 0, absolute: true}))`);

  for (const d of ["Runtime", "Page", "Network", "Log"]) await send(d + ".enable");
  await send("Network.setExtraHTTPHeaders", { headers: { "Cf-Access-Jwt-Assertion": jwt } });
  await send("Browser.grantPermissions", { origin: base, permissions: ["geolocation", "videoCapture"] });
  await send("Emulation.setGeolocationOverride", { latitude: 60.4567, longitude: 26.2251, accuracy: 6 });
  await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
  await send("Page.navigate", { url: base + "/" });
  await until("document.readyState === 'complete' && !!document.querySelector('#start')");
  await click("#start");
  await until("!document.querySelector('#shoot').hidden && document.querySelector('#video').videoWidth > 0");
  await orient();
  await until("document.querySelector('#r-position').textContent.startsWith('60.4567')");
  await until("document.querySelector('#r-heading').textContent.startsWith('Camera faces 90')");
  console.log("readout:", await text("#r-heading"), "|", await text("#r-position"));
  console.log("capture size:", await run("video.videoWidth + 'x' + video.videoHeight"));

  // 1) offline: the shot is kept, also across a reload
  await send("Network.emulateNetworkConditions", { offline: true, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
  await click("#shoot");
  await until("document.querySelectorAll('#pending li').length === 1");
  await run("const t = document.querySelector('#pending textarea'); t.value = 'back of town hall'; t.dispatchEvent(new Event('input'))");
  await click("#pending button");
  await until("document.querySelector('#pending').textContent.includes('Not uploaded yet')");
  await send("Network.emulateNetworkConditions", { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
  problems.length = 0; // the offline failures above are expected
  if (shot) fs.writeFileSync(shot, Buffer.from((await send("Page.captureScreenshot")).data, "base64"));

  // 2) reload: still queued, and it uploads by itself
  await send("Page.reload");
  await new Promise((r) => setTimeout(r, 500));
  await until("document.readyState === 'complete' && document.querySelectorAll('#recent li').length === 1");
  await until("document.querySelectorAll('#pending li').length === 0");
  console.log("recent:", await text("#recent li"));
  await until("document.querySelector('#recent img').naturalWidth > 0");
  if (shot) fs.writeFileSync(shot.replace(".png", "-recent.png"), Buffer.from((await send("Page.captureScreenshot")).data, "base64"));

  // 3) delete, then upload another to leave one sidecar for the caller to print
  await click("#recent button");
  await until("document.querySelectorAll('#recent li').length === 0");
  await click("#start");
  await until("!document.querySelector('#shoot').hidden && document.querySelector('#video').videoWidth > 0");
  await orient();
  await until("document.querySelector('#r-position').textContent.startsWith('60.4567')");
  await click("#shoot");
  await until("document.querySelectorAll('#pending li').length === 1");
  await click("#pending button");
  await until("document.querySelectorAll('#recent li').length === 1");
  assert.deepStrictEqual(problems, []);
  console.log("browser test passed");
  ws.close();
})().catch((e) => { console.error(e); process.exit(1); });

/* Optional local Chromium acceptance: no package dependency, no HTTP listener. */
"use strict";

const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const fs = require("node:fs/promises");
const os = require("node:os");
const path = require("node:path");
const { pathToFileURL } = require("node:url");

async function main([chromium, dir, screenshot]) {
  if (!chromium || !dir) throw Error("Usage: node browser-smoke.cjs CHROMIUM_PATH EXPORTED_DIRECTORY [SCREENSHOT_PATH]");
  const input = path.resolve(dir);
  const corpus = JSON.parse(await fs.readFile(path.join(input, "report.json"), "utf8"));
  const scratch = await fs.mkdtemp(path.join(os.tmpdir(), "mria-browser-"));
  const child = spawn(chromium, [
    "--headless", "--disable-background-networking", "--disable-component-update", "--disable-sync",
    "--no-first-run", "--no-default-browser-check", "--remote-debugging-pipe",
    "--user-data-dir=" + path.join(scratch, "profile"),
  ], { stdio: ["ignore", "ignore", "inherit", "pipe", "pipe"] });
  const exited = new Promise(resolve => {
    child.on("exit", resolve);
    child.on("error", resolve);
  });
  let pending = new Map(), serial = 0, carry = "";
  const errors = [], blockedNetwork = [];
  const send = (method, params = {}, sessionId) => new Promise((resolve, reject) => {
    const id = ++serial;
    const timeout = setTimeout(() => {
      pending.delete(id);
      reject(Error("CDP timeout: " + method));
    }, 12000);
    pending.set(id, message => {
      clearTimeout(timeout);
      if (message.error) reject(Error(message.error.message));
      else resolve(message.result);
    });
    child.stdio[3].write(JSON.stringify({ id, method, params, sessionId }) + "\0");
  });
  child.stdio[3].on("error", () => {}); // resolved by the child-exit race or timeout
  child.stdio[4].setEncoding("utf8");
  child.stdio[4].on("data", chunk => {
    carry += chunk;
    let zero;
    while ((zero = carry.indexOf("\0")) >= 0) {
      const message = JSON.parse(carry.slice(0, zero));
      carry = carry.slice(zero + 1);
      if (pending.has(message.id)) {
        const done = pending.get(message.id);
        pending.delete(message.id);
        done(message);
      } else if (message.method === "Runtime.exceptionThrown") {
        errors.push(message.params.exceptionDetails.text);
      } else if (message.method === "Log.entryAdded" && message.params.entry.level === "error") {
        errors.push(message.params.entry.text);
      } else if (message.method === "Fetch.requestPaused") {
        blockedNetwork.push(message.params.request.url);
        void send("Fetch.failRequest", {requestId: message.params.requestId, errorReason: "BlockedByClient"},
                  message.sessionId).catch(error => errors.push(error.message));
      }
    }
  });
  const repeat = async action => {
    for (let attempt = 0; attempt < 80; attempt++) {
      const result = await action();
      if (result) return result;
      await new Promise(resolve => setTimeout(resolve, 100));
    }
    throw Error("Browser result did not become ready");
  };
  try {
    await Promise.race([send("Browser.getVersion"), exited.then(code => { throw Error("Chromium exited: " + code); })]);
    const { targetId } = await send("Target.createTarget", {url:"about:blank"});
    const { sessionId } = await send("Target.attachToTarget", {targetId, flatten:true});
    const call = (method, params) => send(method, params, sessionId);
    await call("Runtime.enable");
    await call("Log.enable");
    await call("Page.enable");
    await call("Fetch.enable", {patterns: [{urlPattern: "http://*"}, {urlPattern: "https://*"}]});
    const downloads = path.join(scratch, "downloads");
    await fs.mkdir(downloads);
    await send("Browser.setDownloadBehavior", {behavior:"allow", downloadPath:downloads});
    await call("Page.navigate", {url:pathToFileURL(path.join(input, "index.html")).href});
    const evaluate = async expression => {
      const reply = await call("Runtime.evaluate", {expression, returnByValue:true});
      if (reply.exceptionDetails) throw Error(reply.exceptionDetails.text);
      return reply.result.value;
    };
    await repeat(() => evaluate('document.getElementById("fixture")?.options.length === 3'));
    assert.deepEqual(await evaluate('Array.from(document.querySelectorAll("#range-rows th"), x => x.textContent)'),
                     ["A", "B", "C", "D"]);
    await evaluate(`window.changeSelect = (id, value) => {
      const item = document.getElementById(id);
      item.value = value;
      item.dispatchEvent(new Event("change", {bubbles:true}));
    }`);
    for (const row of corpus.comparisons) {
      assert.deepEqual(await evaluate(`(() => {
        window.changeSelect("left-arm", ${JSON.stringify(row.left)});
        window.changeSelect("right-arm", ${JSON.stringify(row.right)});
        return ["lower-delta", "upper-delta", "enclosure"].map(id => document.getElementById(id).textContent);
      })()`), [row.lower_endpoint_delta, row.upper_endpoint_delta, `[${row.possible_interval_enclosure.join(", ")}]`]);
    }
    for (const count of [18, 72]) {
      assert.deepEqual(await evaluate(`(() => {
        window.changeSelect("fixture", "blind-${count}");
        const meter = document.getElementById("receipt-meter");
        return [meter.value, meter.max, document.getElementById("compare").hidden,
                document.querySelectorAll("#views details").length];
      })()`), [count, count, true, 3]);
    }
    await evaluate('document.getElementById("export-selection").click()');
    const downloaded = await repeat(async () => {
      try {
        return JSON.parse(await fs.readFile(path.join(downloads, "blind-72-selection.json"), "utf8"));
      } catch (error) {
        if (error.code !== "ENOENT" && error.name !== "SyntaxError") throw error;
      }
    });
    assert.deepEqual(downloaded.report, corpus.reports.find(item => item.fixture === "blind-72"));
    assert.equal(downloaded.comparison, null);
    assert.equal(downloaded.authorized_for_real_use, false);

    await evaluate('window.changeSelect("fixture", "rp004-replay"); window.changeSelect("left-arm", "A"); window.changeSelect("right-arm", "C");');
    await call("Emulation.setDeviceMetricsOverride", {width:390, height:844, deviceScaleFactor:1, mobile:true});
    await call("Emulation.setEmulatedMedia", {features:[{name:"prefers-color-scheme", value:"dark"}]});
    const fits = await evaluate('document.documentElement.scrollWidth <= innerWidth');
    assert.equal(fits, true);
    assert.deepEqual(blockedNetwork, []);
    assert.deepEqual(errors, []);
    if (screenshot) {
      await call("Emulation.clearDeviceMetricsOverride");
      await call("Emulation.setDeviceMetricsOverride", {width:1120, height:1160, deviceScaleFactor:1, mobile:false});
      await call("Emulation.setEmulatedMedia", {features:[{name:"prefers-color-scheme", value:"light"}]});
      const shot = await call("Page.captureScreenshot", {format:"png"});
      await fs.writeFile(screenshot, Buffer.from(shot.data, "base64"), {flag:"wx"});
    }
    console.log("Browser PASS: 16 exact comparisons, 3 fixtures, actual isolated download, mobile dark layout, no network, no errors.");
  } finally {
    child.kill();
    await exited;
    await fs.rm(scratch, {recursive:true, force:true});
  }
}

main(process.argv.slice(2)).catch(error => {
  console.error(error);
  process.exitCode = 1;
});

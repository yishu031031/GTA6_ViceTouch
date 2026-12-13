// Offline touch test. Set NODE_PATH to a directory containing playwright-core.
const { chromium } = require("playwright-core");
const path = require("node:path");
const assert = require("node:assert/strict");

async function main() {
  const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH ||
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe", headless: true });
  try {
    const page = await browser.newPage({ viewport: {width: 1280, height: 800}, hasTouch: true });
    const errors = [];
    let routeState = {authenticated:true};
    let autoPairCount = 0;
    let logoutCount = 0;
    page.on("pageerror", e => errors.push(e.message));
    await page.route("**/*", route => {
      const p = new URL(route.request().url()).pathname;
      if (p === "/api/auth/status") return route.fulfill({json: routeState});
      if (p === "/api/auth/logout") {
        assert.equal(route.request().method(), "POST");
        logoutCount++;
        return route.fulfill({json: {ok:true}});
      }
      if (p === "/api/auth/device") {
        assert.equal(route.request().headers()["x-vicetouch"],"device");
        autoPairCount++;
        return route.fulfill({json:{ok:true}});
      }
      if (p === "/api/keymap") return route.fulfill({json: require("../config/GTA6-LarpCity-Classic.json")});
      if (!["/", "/styles.css", "/app.js", "/icon.svg", "/manifest.webmanifest"].includes(p)) return route.abort();
      return route.fulfill({path: path.join(__dirname,"..","web",p === "/" ? "index.html" : p)});
    });
    await page.addInitScript(() => {
      window.messages = [];
      localStorage.setItem("gta6_vicetouch_lite_settings_v1", JSON.stringify({videoEnabled:false}));
      window.WebSocket = class {
        static OPEN = 1;
        constructor() {
          this.bufferedAmount = 0;
          this.readyState = 1;
          window.channel = this;
          queueMicrotask(() => this.onopen?.());
        }
        send(text) { const m=JSON.parse(text); if (m.t !== "ping") window.messages.push(m); }
        close() {}
      };
    });
    await page.goto("http://tablet.invalid/");
    await page.waitForSelector("[data-control=onFoot_move]", { timeout: 3000 });
    const checks = await page.evaluate(() => {
      const checks = [];
      function check(cond,name) {
        if(!cond) throw Error(name+" "+JSON.stringify(window.messages));
        checks.push(name);
      }
      function emit(name, type, x=0, y=0, id=1) {
        const el=document.querySelector("[data-control="+name+"]");
        const box=el.getBoundingClientRect();
        el.setPointerCapture=()=>{};
        el.dispatchEvent(new PointerEvent(type, {clientX:box.x+box.width/2+x,clientY:box.y+box.height/2+y,pointerId:id,pointerType:"touch",bubbles:true}));
      }
      const keys=()=>messages.filter(e=>["ku","kd"].includes(e.t)).map(e=>e.t+":"+e.c).join(" ");
      emit("onFoot_move","pointerdown",0,-52);
      emit("onFoot_move","pointercancel");
      check(keys()==="kd:KeyW kd:ShiftLeft ku:KeyW ku:ShiftLeft","run and cancel");
      document.querySelector("[data-mode=vehicle]").click();
      const gas="veh_throttle",brake="veh_brake",steer="veh_steer";
      for(const end of ["pointercancel","lostpointercapture"]) {
        messages.length=0;
        emit(gas,"pointerdown");emit(gas,"pointermove",0,-85);emit(gas,end);
        check(keys()==="kd:KeyW ku:KeyW"&&!document.querySelector(".v-btn.locked"),"cruise "+end);
      }
      messages.length=0;
      emit(gas,"pointerdown");emit(gas,"pointermove",0,-85);emit(gas,"pointerup");
      check(keys()==="kd:KeyW"&&document.querySelector(".v-btn.locked")&&!messages.some(m=>m.t==="mm"),"cruise without moving camera");
      emit(brake,"pointerdown");emit(brake,"pointerup");
      check(keys()==="kd:KeyW ku:KeyW kd:KeyS ku:KeyS","brake unlocks first");
      messages.length=0;
      emit(gas,"pointerdown");emit(gas,"pointermove",0,-85);
      emit(brake,"pointerdown",0,0,2);emit(gas,"pointerup");emit(brake,"pointerup",0,0,2);
      check(keys()==="kd:KeyW ku:KeyW kd:KeyS ku:KeyS"&&!document.querySelector(".v-btn.locked"),"brake before lift");
      messages.length=0;
      emit(steer,"pointerdown",-28);emit(gas,"pointerdown",0,0,2);
      emit(gas,"pointermove",50,0,2);emit(gas,"pointerup",50,0,2);emit(steer,"pointerup");
      check(keys()==="kd:KeyA kd:KeyW ku:KeyW ku:KeyA"&&messages.some(m=>m.t==="mm"),"two-finger corner and camera");
      messages.length=0;
      emit(steer,"pointerdown",28);
      window.dispatchEvent(new Event("blur"));
      emit(steer,"pointermove",-30);
      emit(steer,"pointerdown",30,0,2);
      emit(steer,"pointerup",0,0,2);
      check(keys()==="kd:KeyD kd:KeyD ku:KeyD"&&messages[1].t==="ra","reset and re-grip");
      messages.length=0;
      emit(gas,"pointerdown");emit(gas,"pointermove",40,-20);emit(gas,"pointermove",0,-90);emit(gas,"pointerup");
      check(keys()==="kd:KeyW ku:KeyW"&&messages.some(m=>m.t==="mm"),"pan then look up without locking");
      messages.length=0;
      emit(steer,"pointerdown",14);emit(steer,"pointermove",9);emit(steer,"pointermove",14);
      check(keys()==="kd:KeyD","no chatter near dead zone");
      emit(steer,"pointerup");
      messages.length=0;
      channel.bufferedAmount=5000;
      emit(gas,"pointerdown");emit(gas,"pointermove",50,0);emit(gas,"pointerup");
      check(keys()==="kd:KeyW ku:KeyW"&&!messages.some(m=>m.t==="mm"),"no stale camera backlog");
      return checks;
    });
    console.log(checks);
    for(const [width,height] of [[1280,800],[1024,640],[960,540],[1180,400]]) {
      await page.setViewportSize({width,height});
      for(const mode of ["onFoot","vehicle","flight"]) {
        await page.locator("[data-mode="+mode+"]").click();
        const covered=await page.evaluate(()=>Array.from(document.querySelectorAll(".v-control")).filter(el=>{
          const b=el.getBoundingClientRect();
          return document.elementFromPoint(b.left+b.width/2,b.top+b.height/2)?.closest(".v-control")!==el;
        }).map(el=>el.dataset.control));
        assert.deepEqual(covered,[],mode+" "+width+"x"+height);
      }
    }
    await page.setViewportSize({width:1280,height:800});
    routeState = {authenticated:false, deviceRoute:"relay"};
    await page.reload();
    await page.getByText("当前为中继连接").waitFor({timeout:3000});
    assert.equal(await page.locator("#pairKeypad").isVisible(), false);
    assert.equal(await page.evaluate(()=>!!window.channel),false);
    routeState = {authenticated:false, deviceRoute:"direct"};
    await page.locator("#btnDeviceRetry").tap();
    await page.waitForSelector("[data-control=onFoot_move]", {timeout:3000});
    assert.equal(autoPairCount,1);
    await page.evaluate(()=>channel.onmessage({data:JSON.stringify({t:"hello", focus:{focused:false,guard:true}})}));
    await page.locator("[data-control=onFoot_wheelUp]").tap();
    assert.deepEqual(await page.evaluate(()=>messages),[{t:"focus_game"}]);
    await page.evaluate(()=>channel.onmessage({data:JSON.stringify({t:"focus",focused:true,guard:true,actionOk:true})}));
    await page.locator("[data-control=onFoot_wheelUp]").tap();
    await page.locator("[data-control=onFoot_wheelDown]").tap();
    await page.locator("[data-quick-action='common:map']").tap();
    await page.mouse.move(640,390);
    await page.mouse.wheel(0,-120);
    await page.waitForFunction(()=>messages.filter(m=>m.t==="wh").length===3,null,{timeout:2500});
    assert.deepEqual(await page.evaluate(()=>messages.slice(1)),[
      {t:"wh",d:1},{t:"wh",d:-1},{t:"kd",c:"KeyM"},{t:"ku",c:"KeyM"},{t:"wh",d:1}]);
    await page.evaluate(()=>channel.onclose({code:4004}));
    assert.equal(await page.locator("#deviceCard").isVisible(),true);
    assert.equal(await page.locator("#pairKeypad").isVisible(),false);
    routeState = {authenticated:true, deviceRoute:"direct"};
    await page.reload();
    await page.waitForSelector("[data-control=onFoot_move]", {timeout:3000});
    await page.evaluate(() => {
      channel.onmessage({data:JSON.stringify({t:"hello",privacyEnabled:true,focus:{focused:true,guard:true}})});
      window.RTCPeerConnection = class {
        constructor() { this.connectionState = "connected"; window.testRTC=this; }
        addTransceiver() {}
        createOffer() { return new Promise(()=>{}); }
        getStats() { return new Map(); }
        close() {}
      };
    });
    assert.match(await page.locator("#btnLogout").textContent(), /结束游玩/);
    await page.locator("#btnToggleVideo").tap();
    assert.equal(await page.evaluate(()=>messages.some(m=>m.t==="video_live")),false);
    await page.evaluate(() => {
      const canvas=document.createElement("canvas");
      const stream=canvas.captureStream(5);
      testRTC.ontrack({receiver:{},streams:[stream]});
      canvas.getContext("2d").fillRect(0,0,24,24);
    });
    await page.waitForFunction(()=>messages.some(m=>m.t==="video_live"&&m.playing),null,{timeout:4000});
    await page.evaluate(()=>channel.onmessage({data:JSON.stringify({t:"pong",private:true,ts:performance.now()})}));
    assert.match(await page.locator("#connText").innerText(), /隐私屏/);
    await page.evaluate(()=>channel.onclose({code:4005,reason:"hotkey"}));
    await page.getByText("电脑已恢复显示").waitFor({timeout:2000});
    await page.reload();
    await page.waitForSelector("[data-control=onFoot_move]", {timeout:3000});
    await page.evaluate(()=>channel.onmessage({data:JSON.stringify({
      t:"hello",privacyEnabled:true,sleepDisplaysOnExit:true,focus:{focused:true,guard:true}})}));
    assert.match(await page.locator("#btnLogout").textContent(), /台式机熄屏/);
    await page.locator("#btnMenuDrawer").tap();
    await page.locator("#btnLogout").tap();
    await page.getByText("已退出操控").waitFor({timeout:2500});
    assert.equal(logoutCount, 1);
    console.log("PASS privacy playback, display-off logout and desktop emergency stop");
    routeState = {authenticated:false};
    await page.reload();
    await page.locator("#pairKeypad").waitFor({timeout:3000});
    console.log("PASS direct-only auto pairing, focus recovery, real taps, mouse wheel + relay pause");
    assert.deepEqual(errors,[]);
    console.log("PASS all 3 layouts at 4 viewport sizes");
  } finally { await browser.close(); }
}
main().catch(e=>{console.error(e);process.exitCode=1});

(() => {
  "use strict";

  const STORAGE_SETTINGS_KEY = "gta6_vicetouch_lite_settings_v1";

  const DEFAULT_SETTINGS = {
    videoEnabled: true,
    autoSprint: true,
    ijklCamera: false,
    sensitivity: 1.6,
    invertY: false,
    opacity: 78,
    scale: 100,
  };

  const MOUSE_TOKENS = new Set([
    "mouseLeft",
    "mouseRight",
    "mouseMiddle",
    "mouseBack",
    "mouseForward",
  ]);

  // Single-source keymap loaded from /api/keymap (GTA6-LarpCity-Classic.json)
  let keymapIndex = new Map();

  function indexKeymap(data) {
    keymapIndex = new Map();
    for (const mode of data.modes || []) {
      for (const act of mode.actions || []) {
        keymapIndex.set(`${mode.id}:${act.action}`, act);
      }
    }
  }

  function resolveToken(actionRef, groupIdx, fallback) {
    const act = keymapIndex.get(actionRef);
    if (act && Array.isArray(act.inputs) && act.inputs[groupIdx] && act.inputs[groupIdx][0]) {
      return act.inputs[groupIdx][0];
    }
    return fallback;
  }

  function resolveChord(actionRef, fallback) {
    const act = keymapIndex.get(actionRef);
    if (act && Array.isArray(act.alternatives) && act.alternatives[0]) {
      return act.alternatives[0];
    }
    if (act && Array.isArray(act.inputs) && act.inputs[0]) {
      return act.inputs[0];
    }
    return fallback;
  }

  // Layouts reference GTA6-LarpCity-Classic.json actions directly (Single Source of Truth)
  function buildModeControls(mode) {
    if (mode === "onFoot") {
      const list = [
        {
          id: "onFoot_move",
          kind: "stick",
          label: "移动 / 外推冲刺",
          autoSprintToken: resolveToken("onFoot:sprint", 0, "ShiftLeft"),
          keys: {
            up: resolveToken("onFoot:move", 0, "KeyW"),
            left: resolveToken("onFoot:move", 1, "KeyA"),
            down: resolveToken("onFoot:move", 2, "KeyS"),
            right: resolveToken("onFoot:move", 3, "KeyD"),
          },
          x: 14,
          y: 72,
        },
        { id: "onFoot_wheel", kind: "drag", label: "武器轮盘", sub: "Tab+滑", token: resolveToken("onFoot:wheel", 0, "Tab"), cls: "pill warn", x: 10, y: 20 },
        { id: "onFoot_panel", kind: "chord", label: "换分页", sub: "Tab+Q", chord: resolveChord("onFoot:panel", ["Tab", "KeyQ"]), cls: "pill", x: 22, y: 20 },
        { id: "onFoot_walk", kind: "btn", label: "慢走", sub: "G", token: resolveToken("onFoot:walk", 0, "KeyG"), toggleLock: true, cls: "pill", x: 10, y: 34 },

        { id: "onFoot_cover", kind: "btn", label: "掩体", sub: "Q", token: resolveToken("onFoot:cover", 0, "KeyQ"), cls: "pill", x: 74, y: 18 },
        { id: "onFoot_melee", kind: "btn", label: "近战", sub: "B", token: resolveToken("onFoot:melee", 0, "KeyB"), cls: "pill", x: 85, y: 18 },
        { id: "onFoot_behind", kind: "btn", label: "向后看", sub: "C", token: resolveToken("common:behind", 0, "KeyC"), cls: "pill", x: 95, y: 18 },
        { id: "onFoot_focus", kind: "btn", label: "特殊技", sub: "Caps", token: resolveToken("onFoot:focus", 0, "CapsLock"), cls: "pill warn", x: 74, y: 32 },
        { id: "onFoot_wheelUp", kind: "scroll", label: "切物▲", sub: "滚轮上", delta: 1, cls: "pill", x: 85, y: 32 },
        { id: "onFoot_wheelDown", kind: "scroll", label: "切物▼", sub: "滚轮下", delta: -1, cls: "pill", x: 95, y: 32 },

        // Two-finger optimized right cluster: Fire & Aim both allow simultaneous drag-to-aim
        { id: "onFoot_fire", kind: "btn", label: "射击", sub: "按住+滑", token: resolveToken("onFoot:fire", 0, "mouseLeft"), dragLook: true, cls: "large primary", x: 85, y: 66 },
        { id: "onFoot_aim", kind: "btn", label: "瞄准", sub: "按住+滑", token: resolveToken("onFoot:aim", 0, "mouseRight"), dragLook: true, cls: "accent", x: 72, y: 58 },
        { id: "onFoot_jump", kind: "btn", label: "跳跃", sub: "Space", token: resolveToken("onFoot:jump", 0, "Space"), cls: "", x: 95, y: 54 },
        { id: "onFoot_crouch", kind: "btn", label: "蹲/换弹", sub: "Ctrl", token: resolveToken("onFoot:crouch", 0, "ControlLeft"), cls: "", x: 72, y: 82 },
        { id: "onFoot_interact", kind: "btn", label: "互动/上车", sub: "F", token: resolveToken("onFoot:interact", 0, "KeyF"), cls: "accent", x: 93, y: 80 },
      ];
      if (settings.ijklCamera) list.push(buildIjklFallback());
      return list;
    }

    if (mode === "vehicle") {
      const list = [
        {
          id: "veh_steer",
          kind: "stick",
          label: "A / D 转向",
          horizOnly: true,
          keys: {
            left: resolveToken("vehicle:steer", 0, "KeyA"),
            right: resolveToken("vehicle:steer", 1, "KeyD"),
          },
          x: 16,
          y: 74,
        },
        { id: "veh_leanF", kind: "btn", label: "前倾", sub: "Shift", token: resolveToken("vehicle:lean", 0, "ShiftLeft"), cls: "pill", x: 10, y: 45 },
        { id: "veh_leanB", kind: "btn", label: "后倾", sub: "Ctrl", token: resolveToken("vehicle:lean", 1, "ControlLeft"), cls: "pill", x: 22, y: 45 },
        { id: "veh_horn", kind: "btn", label: "鸣笛", sub: "G", token: resolveToken("vehicle:horn", 0, "KeyG"), cls: "pill", x: 10, y: 18 },
        { id: "veh_radio", kind: "btn", label: "电台", sub: "Q", token: resolveToken("vehicle:radio", 0, "KeyQ"), cls: "pill", x: 22, y: 18 },
        { id: "veh_lights", kind: "btn", label: "车灯", sub: "H", token: resolveToken("vehicle:lights", 0, "KeyH"), cls: "pill warn", x: 34, y: 18 },

        { id: "veh_exit", kind: "btn", label: "上下车", sub: "F", token: resolveToken("vehicle:exit", 0, "KeyF"), cls: "pill accent", x: 93, y: 18 },
        { id: "veh_behind", kind: "btn", label: "向后看", sub: "C", token: resolveToken("vehicle:behind", 0, "KeyC"), cls: "pill", x: 81, y: 18 },
        { id: "veh_fire", kind: "btn", label: "车内射击", sub: "按住+滑", token: resolveToken("onFoot:fire", 0, "mouseLeft"), dragLook: true, cls: "pill primary", x: 93, y: 33 },
        { id: "veh_aim", kind: "btn", label: "车内瞄准", sub: "按住+滑", token: resolveToken("onFoot:aim", 0, "mouseRight"), dragLook: true, cls: "pill", x: 81, y: 33 },

        // Two-finger driving highlight: Throttle supports drag-to-look + swipe-up cruise lock!
        {
          id: "veh_throttle",
          kind: "btn",
          label: "油门",
          sub: "滑视角/上滑锁",
          token: resolveToken("vehicle:drive", 0, "KeyW"),
          dragLook: true,
          swipeUpLock: true,
          cls: "pedal accent",
          x: 92,
          y: 74,
        },
        {
          id: "veh_brake",
          kind: "btn",
          label: "刹车/倒车",
          sub: "S",
          token: resolveToken("vehicle:drive", 1, "KeyS"),
          unlocksToken: resolveToken("vehicle:drive", 0, "KeyW"),
          cls: "pedal primary",
          x: 78,
          y: 76,
        },
        {
          id: "veh_handbrake",
          kind: "btn",
          label: "手刹",
          sub: "Space",
          token: resolveToken("vehicle:handbrake", 0, "Space"),
          cls: "warn",
          x: 64,
          y: 80,
        },
      ];
      if (settings.ijklCamera) list.push(buildIjklFallback());
      return list;
    }

    // flight & puzzle
    return [
      {
        id: "flt_left",
        kind: "stick",
        label: "WASD 升降/偏航",
        keys: {
          up: resolveToken("flight:throttle", 0, "KeyW"),
          down: resolveToken("flight:throttle", 1, "KeyS"),
          left: resolveToken("flight:yaw", 0, "KeyA"),
          right: resolveToken("flight:yaw", 1, "KeyD"),
        },
        x: 15,
        y: 72,
      },
      {
        id: "flt_right",
        kind: "stick",
        label: "IJKL 俯仰/滚转",
        keys: {
          up: resolveToken("flight:pitch", 0, "KeyI"),
          down: resolveToken("flight:pitch", 1, "KeyK"),
          left: resolveToken("flight:roll", 0, "KeyJ"),
          right: resolveToken("flight:roll", 1, "KeyL"),
        },
        x: 85,
        y: 72,
      },
      { id: "flt_gear", kind: "btn", label: "起落架", sub: "G", token: resolveToken("flight:gear", 0, "KeyG"), cls: "pill warn", x: 11, y: 20 },
      { id: "flt_leftDrag", kind: "drag", label: "解谜左摇杆", sub: "侧键4+滑", token: resolveToken("flight:leftDrag", 0, "mouseBack"), cls: "pill", x: 25, y: 20 },
      { id: "flt_action", kind: "btn", label: "飞行动作", sub: "Space", token: resolveToken("flight:flightAction", 0, "Space"), cls: "pill accent", x: 91, y: 20 },
      { id: "flt_rightDrag", kind: "drag", label: "解谜右摇杆", sub: "R+滑", token: resolveToken("flight:rightDrag", 0, "KeyR"), cls: "pill", x: 76, y: 20 },
      { id: "flt_exit", kind: "btn", label: "上下载具", sub: "F", token: resolveToken("vehicle:exit", 0, "KeyF"), cls: "pill", x: 91, y: 36 },
    ];
  }

  function buildIjklFallback() {
    return {
      id: "cam_ijkl_fallback",
      kind: "stick",
      label: "IJKL 镜头",
      keys: {
        up: resolveToken("common:cameraKeys", 0, "KeyI"),
        left: resolveToken("common:cameraKeys", 1, "KeyJ"),
        down: resolveToken("common:cameraKeys", 2, "KeyK"),
        right: resolveToken("common:cameraKeys", 3, "KeyL"),
      },
      x: 56,
      y: 74,
    };
  }

  // -------------------------------------------------------------------------
  // State
  // -------------------------------------------------------------------------
  function cloneObj(obj) {
    return JSON.parse(JSON.stringify(obj));
  }

  let settings = (() => {
    try {
      const raw = localStorage.getItem(STORAGE_SETTINGS_KEY);
      return raw ? Object.assign(cloneObj(DEFAULT_SETTINGS), JSON.parse(raw)) : cloneObj(DEFAULT_SETTINGS);
    } catch {
      return cloneObj(DEFAULT_SETTINGS);
    }
  })();

  let currentMode = "onFoot";
  let authenticated = false;
  let pinInput = "";

  const tokenRefCount = new Map();
  const activeTokensUI = new Set();
  const lockedTokens = new Map(); // token -> button element

  let inputWs = null;
  let inputConnected = false;
  let rttMs = null;
  let webrtcPc = null;
  let privacyEnabled = false;
  let screensCovered = false;
  let lastFrameMarker = null;
  let webrtcSid = "";
  let webrtcFps = 0;
  let webrtcRetryTimer = null;
  let offerController = null;
  let pendingStop = Promise.resolve();
  let wakeLock = null;

  // DOM
  const pairGateEl = document.getElementById("pairGate");
  const pinDisplayEl = document.getElementById("pinDisplay");
  const pairErrorEl = document.getElementById("pairError");
  const stageEl = document.getElementById("stage");
  const videoEl = document.getElementById("remoteVideo");
  const placeholderEl = document.getElementById("videoPlaceholder");
  const placeholderBadge = document.getElementById("placeholderBadge");
  const placeholderTitle = document.getElementById("placeholderTitle");
  const placeholderDesc = document.getElementById("placeholderDesc");
  const lookPadEl = document.getElementById("lookPad");
  const controlsLayerEl = document.getElementById("controlsLayer");
  const connDotEl = document.getElementById("connDot");
  const connTextEl = document.getElementById("connText");
  const focusBannerEl = document.getElementById("focusBanner");
  const focusTextEl = document.getElementById("focusText");
  const activeKeysBarEl = document.getElementById("activeKeysBar");
  const toastEl = document.getElementById("toast");

  function saveSettings() {
    try {
      localStorage.setItem(STORAGE_SETTINGS_KEY, JSON.stringify(settings));
    } catch {}
  }

  let toastTimer = null;
  function showToast(msg) {
    toastEl.textContent = msg;
    toastEl.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove("show"), 2000);
  }

  // -------------------------------------------------------------------------
  // Pairing Gate
  // -------------------------------------------------------------------------
  function renderPin() {
    pinDisplayEl.textContent = pinInput.padEnd(6, "_");
  }

  const pinCard = document.getElementById("pinCard");
  const deviceCard = document.getElementById("deviceCard");
  const retryDevice = document.getElementById("btnDeviceRetry");
  const focusBtn = document.getElementById("btnFocusGame");
  let deviceRoute = null;
  let checkingDevice = false;
  let focusReady = true;

  function showPinGate() {
    pinCard.hidden = false;
    deviceCard.hidden = true;
    pairGateEl.classList.remove("hidden");
  }

  function pauseTablet(route) {
    deviceRoute = route;
    authenticated = inputConnected = false;
    clearTimeout(wsReconnectTimer);
    if (inputWs) {
      inputWs.onclose = null;
      inputWs.close();
      inputWs = null;
    }
    releaseAllInputs("paused", false);
    closeWebRtc(false);
    updateConnBadge();
    focusBannerEl.classList.remove("visible");
    const labels = {
      relay: ["当前为中继连接", "视频和操控已暂停。切换到直连后，点下方按钮继续，无需配对码。"],
      pending: ["等待平板直连", "尚未建立点对点连接。请保持 Tailscale 在线，稍后重新检查。"],
      unknown: ["暂时无法确认设备或直连", "已暂停视频和操控。请确认 Tailscale 处于已连接状态。"],
      offline: ["无法连接电脑", "请检查 Tailscale 和电脑端的 ViceTouch 服务。"],
      localStop: ["电脑已恢复显示", "本机已通过快捷键结束操控。可重新连接开始游玩。"],
      privacyError: ["隐私屏幕未能启动", "已停止操控和视频。请检查电脑是否占用了 Ctrl + Alt + Shift + F11。"],
      signedOut: ["已退出操控", "这台平板可以通过设备验证重新连接。"]
    };
    const [title, hint] = labels[route] || labels.unknown;
    document.getElementById("deviceTitle").textContent = title;
    document.getElementById("deviceHint").textContent = hint;
    pinCard.hidden = true;
    deviceCard.hidden = false;
    pairGateEl.classList.remove("hidden");
  }

  let pairing = false;
  async function submitPairing() {
    if (pairing) return;
    if (pinInput.length !== 6) {
      pairErrorEl.textContent = "请输入完整的 6 位配对码";
      return;
    }
    pairing = true;
    pairErrorEl.textContent = "验证中…";
    try {
      const resp = await fetch("/api/auth/pair", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code: pinInput }),
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) {
        pairErrorEl.textContent = data.error || "配对失败";
        pinInput = "";
        renderPin();
        return;
      }
      pairErrorEl.textContent = "";
      authenticated = true;
      pairGateEl.classList.add("hidden");
      await bootAuthenticatedSession();
    } catch {
      pairErrorEl.textContent = "无法连接电脑端服务，请检查网络";
    } finally {
      pairing = false;
    }
  }

  document.querySelectorAll("#pairKeypad [data-digit]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (pinInput.length >= 6) return;
      pinInput += btn.dataset.digit;
      pairErrorEl.textContent = "";
      renderPin();
      if (pinInput.length === 6) submitPairing();
    });
  });

  document.getElementById("btnPinDel").addEventListener("click", () => {
    pinInput = pinInput.slice(0, -1);
    renderPin();
  });

  document.getElementById("btnPinSubmit").addEventListener("click", submitPairing);

  window.addEventListener("keydown", (e) => {
    if (authenticated || pinCard.hidden) return;
    if (/^[0-9]$/.test(e.key) && pinInput.length < 6) {
      pinInput += e.key;
      renderPin();
      if (pinInput.length === 6) submitPairing();
    } else if (e.key === "Backspace") {
      pinInput = pinInput.slice(0, -1);
      renderPin();
    } else if (e.key === "Enter") {
      submitPairing();
    }
  });

  // -------------------------------------------------------------------------
  // Input Channel & Safety Release
  // -------------------------------------------------------------------------
  function sendInput(payload) {
    if (inputWs && inputWs.readyState === WebSocket.OPEN) {
      inputWs.send(JSON.stringify(payload));
    }
  }

  function pressToken(token) {
    if (!token || !inputConnected) return;
    const prev = tokenRefCount.get(token) || 0;
    tokenRefCount.set(token, prev + 1);
    if (prev === 0) {
      if (MOUSE_TOKENS.has(token)) sendInput({ t: "md", b: token });
      else sendInput({ t: "kd", c: token });
      activeTokensUI.add(token);
      renderActiveChips();
    }
  }

  function releaseToken(token) {
    if (!token) return;
    const prev = tokenRefCount.get(token) || 0;
    if (prev <= 1) {
      tokenRefCount.delete(token);
      if (prev === 1) {
        if (MOUSE_TOKENS.has(token)) sendInput({ t: "mu", b: token });
        else sendInput({ t: "ku", c: token });
      }
      activeTokensUI.delete(token);
      renderActiveChips();
    } else {
      tokenRefCount.set(token, prev - 1);
    }
  }

  function unlockToken(token) {
    const el = lockedTokens.get(token);
    if (!el) return;
    lockedTokens.delete(token);
    el.classList.remove("locked", "active");
    releaseToken(token);
  }

  function sendMouseDelta(dx, dy) {
    // Ignore stale look samples on a congested link. Never queue motion ahead of a key-up.
    if (!inputConnected || !inputWs || inputWs.bufferedAmount > 2048) return;
    const s = Number(settings.sensitivity) || 1.6;
    const fx = dx * s;
    const fy = dy * s * (settings.invertY ? -1 : 1);
    if (Math.abs(fx) < 0.01 && Math.abs(fy) < 0.01) return;
    sendInput({
      t: "mm",
      dx: Math.round(fx * 100) / 100,
      dy: Math.round(fy * 100) / 100,
    });
  }

  function releaseAllInputs(reason, notify = true) {
    lookPointers.clear();
    lookPadEl.classList.remove("active");
    document.querySelectorAll(".v-control,[data-quick-action],[data-drawer-key]").forEach(el => {
      el.dispatchEvent(new Event("vt-reset"));
    });
    tokenRefCount.clear();
    activeTokensUI.clear();
    lockedTokens.clear();
    document.querySelectorAll(".v-btn.active, .v-btn.locked, .v-stick.active, .v-stick.sprinting").forEach((el) => {
      el.classList.remove("active", "locked", "sprinting");
    });
    document.querySelectorAll(".stick-knob").forEach((el) => {
      el.style.transform = "translate(0px, 0px)";
    });
    renderActiveChips();
    if (notify) sendInput({ t: "ra", r: reason || "client_safety" });
  }

  function renderActiveChips() {
    if (activeTokensUI.size === 0) {
      activeKeysBarEl.innerHTML = "";
      return;
    }
    activeKeysBarEl.innerHTML = Array.from(activeTokensUI)
      .map((tok) => `<span class="key-chip">${tok.replace(/^Key/, "")}</span>`)
      .join("");
  }

  function updateConnBadge() {
    connDotEl.classList.toggle("online", inputConnected);
    if (!authenticated) {
      connTextEl.textContent = "未配对";
      return;
    }
    if (!inputConnected) {
      connTextEl.textContent = "重连中…";
      return;
    }
    const parts = [];
    if (rttMs !== null) parts.push(`${rttMs}ms`);
    if (!settings.videoEnabled) parts.push("纯控");
    else if (webrtcFps > 0) parts.push(`${webrtcFps}fps`);
    if (screensCovered) parts.push("隐私屏");
    else if (privacyEnabled && settings.videoEnabled) parts.push("待遮挡");
    if (deviceRoute === "direct") parts.unshift("直连");
    connTextEl.textContent = parts.length ? parts.join(" · ") : "已连接";
  }

  function updateFocusBanner(focus) {
    focusReady = !!focus && (!focus.guard || focus.focused);
    focusBtn.disabled = false;
    if (focusReady) {
      focusBannerEl.classList.remove("visible");
      return;
    }
    focusTextEl.textContent = focus?.actionOk === false
      ? "Windows 未切换窗口。请在电脑或 ToDesk 点一下游戏窗口。"
      : "游戏不在前台，操控已暂停";
    focusBannerEl.classList.add("visible");
  }

  // -------------------------------------------------------------------------
  // WebSocket Input Connection
  // -------------------------------------------------------------------------
  let wsReconnectTimer = null;
  function connectInputWs() {
    clearTimeout(wsReconnectTimer);
    if (!authenticated) return;
    if (inputWs) {
      try {
        inputWs.onclose = null;
        inputWs.close();
      } catch {}
    }
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${proto}//${window.location.host}/ws/input`);
    inputWs = ws;

    ws.onopen = () => {
      if (ws !== inputWs) return;
      releaseAllInputs("reconnect", false);
      inputConnected = true;
      updateConnBadge();
    };

    ws.onmessage = (ev) => {
      if (ws !== inputWs) return;
      try {
        const msg = JSON.parse(ev.data);
        if (msg.t === "reset") {
          releaseAllInputs("watchdog", false);
        } else if (msg.t === "pong") {
          const covered = privacyEnabled && msg.private === true;
          if (covered && !screensCovered) showToast("电脑屏幕已遮黑 · 菜单中可结束游玩");
          if (!covered && screensCovered && settings.videoEnabled) {
            releaseAllInputs("privacy_inactive");
            showToast("电脑已恢复显示，请等待隐私屏重新启用");
          }
          screensCovered = covered;
          rttMs = Math.max(0, Math.round(performance.now() - msg.ts));
          updateConnBadge();
        } else if (msg.t === "hello") {
          privacyEnabled = deviceRoute === "direct" && msg.privacyEnabled === true;
          const endText = msg.sleepDisplaysOnExit ? "台式机熄屏，游戏继续运行" : "恢复电脑显示并退出操控";
          document.getElementById("btnLogout").innerHTML = privacyEnabled
            ? "结束游玩<small>" + endText + "</small>"
            : "退出配对<small>清除凭证</small>";
          updateFocusBanner(msg.focus);
          if (deviceRoute === "direct" && settings.videoEnabled && !webrtcPc) startWebRtc();
        } else if (msg.t === "focus") {
          updateFocusBanner(msg);
          if (!msg.focused) releaseAllInputs("focus", false);
          if (msg.focused && msg.actionOk) showToast("已切回游戏，可以操控");
        } else if (msg.t === "input_ok") {
          showToast("电脑已接收操作");
        } else if (msg.t === "input_failed") {
          showToast(msg.capture ? "未捕获鼠标，请检查游戏窗口是否被遮挡" : "Windows 未接收操作，请检查游戏权限");
        } else if (msg.t === "captured") {
          showToast("已点击游戏窗口中心");
        } else if (msg.t === "replaced") {
          showToast(msg.reason || "控制权已被另一设备接管");
        }
      } catch {}
    };

    ws.onclose = (ev) => {
      inputConnected = false;
      rttMs = null;
      releaseAllInputs("disconnected", false);
      updateConnBadge();
      screensCovered = false;
      if (ev.code === 4005) return pauseTablet(ev.reason === "hotkey" ? "localStop" : "privacyError");
      if (ev.code === 4004) return pauseTablet(ev.reason === "relay" ? "relay" : "pending");
      if (ev.code === 4003) {
        if (deviceRoute) return pauseTablet("signedOut");
        authenticated = false;
        pinInput = "";
        renderPin();
        closeWebRtc(false);
        showPinGate();
        return;
      }
      if (ev.code === 4001) {
        if (deviceRoute) pauseTablet("signedOut");
        return;
      }
      if (deviceRoute) closeWebRtc(false);
      if (authenticated) {
        wsReconnectTimer = setTimeout(async () => {
          if (!authenticated || ws !== inputWs) return;
          try {
            const status = await (await fetch("/api/auth/status", {cache: "no-store"})).json();
            if (status.deviceRoute && status.deviceRoute !== "direct") return pauseTablet(status.deviceRoute);
            if (!status.authenticated) {
              if (deviceRoute) return checkSession();
              authenticated = false;
              closeWebRtc(false);
              pinInput = "";
              renderPin();
              showPinGate();
              return;
            }
          } catch {}
          if (ws === inputWs) connectInputWs();
        }, 850);
      }
    };

    ws.onerror = () => {
      try { ws.close(); } catch {}
    };
  }

  // -------------------------------------------------------------------------
  // WebRTC WHEP Low-Latency Video Player (MediaMTX + NVENC)
  // -------------------------------------------------------------------------
  function closeWebRtc(stopServerPipeline) {
    clearTimeout(webrtcRetryTimer);
    if (offerController) offerController.abort();
    offerController = null;
    if (webrtcPc) {
      try { webrtcPc.close(); } catch {}
      webrtcPc = null;
    }
    lastFrameMarker = null;
    videoEl.srcObject = null;
    webrtcFps = 0;
    if (webrtcSid) {
      const sid = webrtcSid;
      webrtcSid = "";
      fetch(`/api/webrtc/whep?sid=${encodeURIComponent(sid)}`, { method: "DELETE" }).catch(() => {});
    }
    if (stopServerPipeline) {
      pendingStop = fetch("/api/media/stop", { method: "POST" }).catch(() => {});
    }
  }

  async function startWebRtc() {
    closeWebRtc(false);
    if (!authenticated || !settings.videoEnabled) return;
    const attempt = new AbortController();
    offerController = attempt;
    await pendingStop;
    if (attempt.signal.aborted) return;

    placeholderEl.classList.remove("hidden");
    placeholderBadge.textContent = "WebRTC 连接中";
    placeholderTitle.textContent = "正在连接 NVENC 720p30 硬件视频流…";
    placeholderDesc.textContent = "首次连接需等待 FFmpeg 捕获 LarpCity 窗口并生成首个关键帧（约 1-2 秒）。";

    try {
      const pc = new RTCPeerConnection({ iceServers: [] });
      webrtcPc = pc;
      pc.addTransceiver("video", { direction: "recvonly" });

      pc.ontrack = (ev) => {
        if (pc !== webrtcPc) return;
        // Prefer the smallest supported decoder buffer. Browsers still handle network jitter.
        try {
          if ("jitterBufferTarget" in ev.receiver) ev.receiver.jitterBufferTarget = 0;
          else if ("playoutDelayHint" in ev.receiver) ev.receiver.playoutDelayHint = 0;
        } catch {}
        if (ev.streams && ev.streams[0]) {
          videoEl.srcObject = ev.streams[0];
        } else {
          const ms = new MediaStream([ev.track]);
          videoEl.srcObject = ms;
        }
        videoEl.play().catch(() => {});
        placeholderEl.classList.add("hidden");
      };

      pc.onconnectionstatechange = () => {
        if (pc !== webrtcPc) return;
        if (pc.connectionState === "connected") {
          clearTimeout(webrtcRetryTimer);
          placeholderEl.classList.add("hidden");
          showToast("WebRTC 画面已接通");
        } else if (pc.connectionState === "failed" || pc.connectionState === "disconnected") {
          webrtcFps = 0;
          if (settings.videoEnabled && authenticated) {
            placeholderEl.classList.remove("hidden");
            placeholderBadge.textContent = "画面重连中";
            placeholderTitle.textContent = "WebRTC 连接波动，正在自动恢复…";
            clearTimeout(webrtcRetryTimer);
            webrtcRetryTimer = setTimeout(startWebRtc, 1800);
          }
        }
      };

      const offer = await pc.createOffer();
      await pc.setLocalDescription(offer);

      // Brief wait for local ICE candidates (capped at 450ms for fast connect)
      await new Promise((resolve) => {
        if (pc.iceGatheringState === "complete") return resolve();
        const timer = setTimeout(resolve, 450);
        pc.addEventListener("icegatheringstatechange", () => {
          if (pc.iceGatheringState === "complete") {
            clearTimeout(timer);
            resolve();
          }
        });
      });

      const resp = await fetch("/api/webrtc/whep", {
        method: "POST",
        headers: { "Content-Type": "application/sdp" },
        body: pc.localDescription.sdp,
        signal: attempt.signal,
      });

      if (attempt.signal.aborted || pc !== webrtcPc) return;
      if (resp.status === 403 && deviceRoute) {
        const blocked = await resp.json();
        return pauseTablet(blocked.deviceRoute || "unknown");
      }
      if (resp.status === 401) {
        if (deviceRoute) return pauseTablet("signedOut");
        authenticated = false;
        showPinGate();
        return;
      }

      if (!resp.ok) {
        const errText = await resp.text();
        placeholderBadge.textContent = "等待视频服务就绪";
        placeholderTitle.textContent = "尚未拉到视频流";
        placeholderDesc.textContent = errText || "请确认游戏与电脑端 FFmpeg/MediaMTX 已在桌面会话运行。";
        webrtcRetryTimer = setTimeout(startWebRtc, 3000);
        return;
      }

      webrtcSid = resp.headers.get("X-WHEP-Session") || "";
      const answerSdp = await resp.text();
      if (pc !== webrtcPc) return;
      await pc.setRemoteDescription({ type: "answer", sdp: answerSdp });
    } catch (err) {
      if (attempt.signal.aborted) return;
      placeholderBadge.textContent = "WebRTC 协商失败";
      placeholderTitle.textContent = "视频连接失败";
      placeholderDesc.textContent = String(err);
      webrtcRetryTimer = setTimeout(startWebRtc, 3000);
    }
  }

  // Confirm playback, not merely a loaded page or an SDP negotiation.
  function videoAdvancing() {
    if (!privacyEnabled || !settings.videoEnabled || document.hidden || !videoEl.srcObject ||
        !webrtcPc || videoEl.paused || videoEl.readyState < 2 ||
        webrtcPc.connectionState === "disconnected" || webrtcPc.connectionState === "failed") return false;
    let frames;
    try { frames = videoEl.getVideoPlaybackQuality?.()?.totalVideoFrames; } catch {}
    const marker = frames > 0 ? frames : videoEl.currentTime;
    const changed = marker !== lastFrameMarker;
    lastFrameMarker = marker;
    return changed;
  }

  videoEl.addEventListener("playing", () => {
    if (inputConnected && videoAdvancing()) sendInput({ t: "video_live", playing: true });
  });

  // Heartbeat + WebRTC real FPS stats
  setInterval(async () => {
    if (inputWs && inputWs.readyState === WebSocket.OPEN) {
      sendInput({ t: "ping", ts: performance.now(), playing: videoAdvancing() });
    }
    if (webrtcPc && webrtcPc.connectionState === "connected") {
      try {
        const stats = await webrtcPc.getStats();
        let fps = 0;
        stats.forEach((report) => {
          if (report.type === "inbound-rtp" && report.kind === "video") {
            if (typeof report.framesPerSecond === "number") {
              fps = Math.round(report.framesPerSecond);
            }
          }
        });
        webrtcFps = fps;
      } catch {}
    } else {
      webrtcFps = 0;
    }
    updateConnBadge();
  }, 1000);

  // -------------------------------------------------------------------------
  // Right-Half Look Pad (Multi-Touch Relative Mouse Delta)
  // -------------------------------------------------------------------------
  const lookPointers = new Map();
  lookPadEl.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    lookPadEl.setPointerCapture(e.pointerId);
    lookPointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    lookPadEl.classList.add("active");
  });

  const motionEvent = window.isSecureContext && "onpointerrawupdate" in window
    ? "pointerrawupdate" : "pointermove";
  lookPadEl.addEventListener(motionEvent, (e) => {
    const prev = lookPointers.get(e.pointerId);
    if (!prev) return;
    e.preventDefault();
    const dx = e.clientX - prev.x;
    const dy = e.clientY - prev.y;
    prev.x = e.clientX;
    prev.y = e.clientY;
    sendMouseDelta(dx, dy);
  });

  function endLook(e) {
    if (!lookPointers.has(e.pointerId)) return;
    lookPointers.delete(e.pointerId);
    if (lookPointers.size === 0) lookPadEl.classList.remove("active");
  }
  lookPadEl.addEventListener("pointerup", endLook);
  lookPadEl.addEventListener("pointercancel", endLook);
  lookPadEl.addEventListener("lostpointercapture", endLook);

  // -------------------------------------------------------------------------
  // Controls Rendering (Auto-Sprint Stick, Throttle Drag+Cruise Lock, etc.)
  // -------------------------------------------------------------------------
  function createButtonElement(ctrl) {
    const el = document.createElement("div");
    el.dataset.control = ctrl.id;
    el.className = `v-control v-btn ${ctrl.cls || ""}`;
    el.innerHTML = `<span class="lbl">${ctrl.label}</span>${ctrl.sub ? `<span class="sub">${ctrl.sub}</span>` : ""}`;
    el.style.left = `${ctrl.x}%`;
    el.style.top = `${ctrl.y}%`;

    if (ctrl.kind === "scroll") {
      el.addEventListener("pointerdown", (e) => {
        e.preventDefault();
        e.stopPropagation();
        el.classList.add("active");
        sendInput({ t: "wh", d: ctrl.delta });
        setTimeout(() => el.classList.remove("active"), 120);
      });
      return el;
    }

    if (ctrl.kind === "chord") {
      el.addEventListener("pointerdown", (e) => {
        e.preventDefault();
        e.stopPropagation();
        el.classList.add("active");
        sendInput({ t: "ch", k: ctrl.chord });
        setTimeout(() => el.classList.remove("active"), 160);
      });
      return el;
    }

    const pointers = new Map();
    let lastTapTime = -Infinity;
    el.addEventListener("vt-reset", () => {
      pointers.clear();
      lastTapTime = -Infinity;
      el.classList.remove("locked", "active", "lock-ready");
    });
    if (ctrl.swipeUpLock) {
      el.addEventListener("vt-brake", () => {
        if (pointers.size) releaseToken(ctrl.token);
        pointers.clear();
        unlockToken(ctrl.token);
        el.classList.remove("locked", "active", "lock-ready");
      });
    }

    el.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      e.stopPropagation();
      el.setPointerCapture(e.pointerId);

      // Braking immediately unlocks cruise control on throttle
      if (ctrl.unlocksToken) {
        controlsLayerEl.querySelector('[data-control="veh_throttle"]')?.dispatchEvent(new Event("vt-brake"));
      }
      if (ctrl.swipeUpLock && (tokenRefCount.has("KeyS") || pointers.size)) return;

      // Tapping an already-locked button unlocks it
      if (lockedTokens.has(ctrl.token)) {
        unlockToken(ctrl.token);
        showToast(`${ctrl.label}已取消锁定`);
        return;
      }

      const now = performance.now();
      const isDoubleTap = Boolean(ctrl.toggleLock) && now - lastTapTime < 300;
      lastTapTime = now;

      pointers.set(e.pointerId, {
        startX: e.clientX,
        startY: e.clientY,
        x: e.clientX,
        y: e.clientY,
        lockArmed: isDoubleTap,
      });

      if (pointers.size === 1) {
        pressToken(ctrl.token);
        el.classList.add("active");
      }
    });

    el.addEventListener(motionEvent, (e) => {
      const st = pointers.get(e.pointerId);
      if (!st) return;
      e.preventDefault();
      const dx = e.clientX - st.x;
      const dy = e.clientY - st.y;
      st.x = e.clientX;
      st.y = e.clientY;

      // A short, nearly vertical swipe arms cruise. Only a real lift commits it.
      if (ctrl.swipeUpLock) {
        const up = st.startY - e.clientY;
        const side = Math.abs(e.clientX - st.startX);
        st.lookOnly = st.lookOnly || side > 24 || up < -10;
        // Reserve only an upward stroke on the throttle for cruise. A pan starts
        // immediately on sideways movement. The free look area is unaffected.
        const vertical = !st.lookOnly && up > 0 && side <= Math.max(3, up * 0.36);
        st.lockArmed = vertical && up >= (st.lockArmed ? 46 : 64);
        el.classList.toggle("lock-ready", st.lockArmed);
        if (vertical) return;
      }

      if (ctrl.dragLook || ctrl.kind === "drag") {
        sendMouseDelta(dx, dy);
      }
    });

    const endPtr = (e) => {
      const st = pointers.get(e.pointerId);
      if (!st) return;
      pointers.delete(e.pointerId);
      if (pointers.size === 0) {
        el.classList.remove("lock-ready");
        if (e.type !== "pointerup") lastTapTime = -Infinity;
        if (e.type === "pointerup" && st.lockArmed && (ctrl.toggleLock || ctrl.swipeUpLock)) {
          if (ctrl.swipeUpLock) showToast("已锁油门，点油门或刹车解除");
          lockedTokens.set(ctrl.token, el);
          el.classList.add("locked");
        } else {
          el.classList.remove("active");
          releaseToken(ctrl.token);
        }
      }
    };

    el.addEventListener("pointerup", endPtr);
    el.addEventListener("pointercancel", endPtr);
    el.addEventListener("lostpointercapture", endPtr);
    return el;
  }

  function createStickElement(ctrl) {
    const el = document.createElement("div");
    el.dataset.control = ctrl.id;
    el.className = `v-control v-stick ${ctrl.horizOnly ? "horiz-only" : ""}`;
    el.innerHTML = `
      <div class="stick-ring"></div>
      ${ctrl.keys.up ? `<span class="stick-dir up">${ctrl.keys.up.replace("Key", "")}</span>` : ""}
      ${ctrl.keys.down ? `<span class="stick-dir down">${ctrl.keys.down.replace("Key", "")}</span>` : ""}
      ${ctrl.keys.left ? `<span class="stick-dir left">${ctrl.keys.left.replace("Key", "")}</span>` : ""}
      ${ctrl.keys.right ? `<span class="stick-dir right">${ctrl.keys.right.replace("Key", "")}</span>` : ""}
      <div class="stick-knob"></div>
      <span class="stick-tag">${ctrl.label}</span>
    `;
    el.style.left = `${ctrl.x}%`;
    el.style.top = `${ctrl.y}%`;

    const knob = el.querySelector(".stick-knob");
    const heldDirs = new Set();
    let sprinting = false;
    let activePid = null;
    let centerX = 0;
    let centerY = 0;
    let maxRadius = 50;
    // Hysteresis keeps small steering corrections from chattering at the center.
    const deadzone = ctrl.horizOnly ? 0.15 : 0.20;
    const threshold = key => heldDirs.has(key) ? deadzone * 0.67 : deadzone;
    el.addEventListener("vt-reset", () => {
      activePid = null;
      heldDirs.clear();
      sprinting = false;
      el.classList.remove("active", "sprinting");
      knob.style.transform = "translate(0px, 0px)";
    });

    function setAutoSprint(nextSprint) {
      if (!ctrl.autoSprintToken || nextSprint === sprinting) return;
      sprinting = nextSprint;
      el.classList.toggle("sprinting", sprinting);
      if (sprinting) pressToken(ctrl.autoSprintToken);
      else releaseToken(ctrl.autoSprintToken);
    }

    function syncDirections(nx, ny, mag) {
      const next = new Set();
      if (ctrl.keys.left && nx < -threshold(ctrl.keys.left)) next.add(ctrl.keys.left);
      if (ctrl.keys.right && nx > threshold(ctrl.keys.right)) next.add(ctrl.keys.right);
      if (!ctrl.horizOnly) {
        if (ctrl.keys.up && ny < -threshold(ctrl.keys.up)) next.add(ctrl.keys.up);
        if (ctrl.keys.down && ny > threshold(ctrl.keys.down)) next.add(ctrl.keys.down);
      }

      for (const k of heldDirs) {
        if (!next.has(k)) {
          releaseToken(k);
          heldDirs.delete(k);
        }
      }
      for (const k of next) {
        if (!heldDirs.has(k)) {
          pressToken(k);
          heldDirs.add(k);
        }
      }

      // Outer-ring auto-sprint with hysteresis (engage > 0.84, disengage < 0.72)
      if (ctrl.autoSprintToken && settings.autoSprint && !ctrl.horizOnly &&
          !tokenRefCount.has(resolveToken("onFoot:walk", 0, "KeyG"))) {
        if (!sprinting && mag >= 0.84 && ny < -0.25) {
          setAutoSprint(true);
        } else if (sprinting && (mag < 0.72 || ny >= -0.1)) {
          setAutoSprint(false);
        }
      } else if (sprinting) {
        setAutoSprint(false);
      }
    }

    function updateStick(clientX, clientY) {
      let dx = clientX - centerX;
      let dy = ctrl.horizOnly ? 0 : clientY - centerY;
      const dist = Math.hypot(dx, dy);
      if (dist > maxRadius) {
        const ratio = maxRadius / dist;
        dx *= ratio;
        dy *= ratio;
      }
      knob.style.transform = `translate(${dx.toFixed(1)}px, ${dy.toFixed(1)}px)`;
      syncDirections(dx / maxRadius, dy / maxRadius, Math.min(1, dist / maxRadius));
    }

    el.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (activePid !== null) return;
      activePid = e.pointerId;
      el.setPointerCapture(e.pointerId);
      const rect = el.getBoundingClientRect();
      centerX = rect.left + rect.width / 2;
      centerY = rect.top + rect.height / 2;
      maxRadius = Math.max(30, (ctrl.horizOnly ? rect.width : rect.height) * 0.34);
      el.classList.add("active");
      updateStick(e.clientX, e.clientY);
    });

    el.addEventListener(motionEvent, (e) => {
      if (e.pointerId !== activePid) return;
      e.preventDefault();
      updateStick(e.clientX, e.clientY);
    });

    const resetStick = (e) => {
      if (e.pointerId !== activePid) return;
      activePid = null;
      el.classList.remove("active");
      knob.style.transform = "translate(0px, 0px)";
      syncDirections(0, 0, 0);
      setAutoSprint(false);
    };
    el.addEventListener("pointerup", resetStick);
    el.addEventListener("pointercancel", resetStick);
    el.addEventListener("lostpointercapture", resetStick);

    return el;
  }

  function renderControls() {
    controlsLayerEl.innerHTML = "";
    for (const ctrl of buildModeControls(currentMode)) {
      const el = ctrl.kind === "stick" ? createStickElement(ctrl) : createButtonElement(ctrl);
      controlsLayerEl.appendChild(el);
    }
  }

  function switchMode(mode) {
    releaseAllInputs(`mode_switch_${mode}`);
    currentMode = mode;
    document.querySelectorAll("#topBar [data-mode]").forEach((btn) => {
      btn.classList.toggle("mode-active", btn.dataset.mode === mode);
    });
    renderControls();
    const names = { onFoot: "步行模式", vehicle: "驾驶模式", flight: "飞行/解谜模式" };
    showToast(`已切换：${names[mode]}`);
  }

  // -------------------------------------------------------------------------
  // HUD, Drawers & Settings Wiring
  // -------------------------------------------------------------------------
  document.querySelectorAll("#topBar [data-mode]").forEach((btn) => {
    btn.addEventListener("click", () => switchMode(btn.dataset.mode));
  });

  document.querySelectorAll("[data-quick-action],[data-drawer-key]").forEach(btn => {
    const ref = btn.dataset.quickAction;
    const defaults = { "common:map": "KeyM", "common:phone": "KeyT", "common:pause": "Escape" };
    const key = () => btn.dataset.drawerKey || resolveToken(ref, 0, defaults[ref]);
    let pid = null;
    const reset = () => {
      pid = null;
      btn.classList.remove("pressed", "active");
    };
    btn.addEventListener("vt-reset", reset);
    btn.addEventListener("pointerdown", e => {
      if (pid !== null) return;
      e.preventDefault();
      pid = e.pointerId;
      btn.setPointerCapture(pid);
      btn.classList.add(ref ? "pressed" : "active");
      pressToken(key());
    });
    const end = e => {
      if (pid !== e.pointerId) return;
      releaseToken(key());
      reset();
    };
    for (const name of ["pointerup", "pointercancel", "lostpointercapture"]) btn.addEventListener(name, end);
  });

  document.querySelectorAll("[data-drawer-chord]").forEach((btn) => {
    const chord = btn.dataset.drawerChord.split(",");
    btn.addEventListener("click", () => {
      sendInput({ t: "ch", k: chord });
      showToast(`已发送 ${chord.join("+")}`);
    });
  });

  function openDrawer(id) {
    releaseAllInputs("open_drawer");
    document.getElementById(id).classList.add("open");
  }
  function closeDrawer(id) {
    document.getElementById(id).classList.remove("open");
  }

  document.getElementById("btnMenuDrawer").addEventListener("click", () => openDrawer("menuDrawer"));
  document.getElementById("btnSettings").addEventListener("click", () => openDrawer("settingsDrawer"));
  document.querySelectorAll("[data-close-drawer]").forEach((btn) => {
    btn.addEventListener("click", () => closeDrawer(btn.dataset.closeDrawer));
  });
  document.querySelectorAll(".drawer-backdrop").forEach((bd) => {
    bd.addEventListener("click", (e) => {
      if (e.target === bd) bd.classList.remove("open");
    });
  });

  function requestGameFocus() {
    if (!inputConnected) return showToast("控制通道未连接");
    if (focusBtn.disabled) return;
    focusBtn.disabled = true;
    focusTextEl.textContent = "正在切回游戏…";
    releaseAllInputs("refocus", false);
    sendInput({ t: "focus_game" });
    setTimeout(() => {
      if (!focusBtn.disabled) return;
      focusBtn.disabled = false;
      if (!focusReady) focusTextEl.textContent = "未收到确认，请再试一次";
    }, 2500);
  }
  // An unfocused first tap only requests focus. Never replay its game action.
  document.addEventListener("pointerdown", e => {
    if (!authenticated || !e.target.closest(".v-control, [data-quick-action], [data-drawer-key], #lookPad")) return;
    if (inputConnected && focusReady) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    if (inputConnected) requestGameFocus();
    else showToast("控制通道正在重连");
  }, true);

  stageEl.addEventListener("wheel", e => {
    if (!authenticated || !inputConnected || e.ctrlKey || !e.deltaY) return;
    e.preventDefault();
    if (!focusReady) return showToast("请先切回游戏");
    sendInput({t: "wh", d: e.deltaY < 0 ? 1 : -1});
  }, { passive: false });

  const triggerCapture = () => {
    if (!focusReady) return requestGameFocus();
    sendInput({ t: "cap" });
  };
  document.getElementById("btnCaptureMouse").addEventListener("click", triggerCapture);
  document.getElementById("btnDrawerCapture").addEventListener("click", triggerCapture);
  focusBtn.addEventListener("click", requestGameFocus);

  document.getElementById("btnEmergencyRelease").addEventListener("click", () => {
    releaseAllInputs("emergency_button");
    showToast("已释放全部虚拟按键");
  });

  document.getElementById("btnReconnectVideo").addEventListener("click", () => {
    closeDrawer("menuDrawer");
    settings.videoEnabled = true;
    saveSettings();
    applyVisualSettings();
    startWebRtc();
  });

  document.getElementById("btnLogout").addEventListener("click", async () => {
    releaseAllInputs("logout");
    authenticated = false;
    clearTimeout(wsReconnectTimer);
    closeWebRtc(false);
    if (inputWs) try { inputWs.close(); } catch {}
    await fetch("/api/auth/logout", { method: "POST", keepalive: true }).catch(() => {});
    pinInput = "";
    renderPin();
    closeDrawer("menuDrawer");
    if (deviceRoute) return pauseTablet("signedOut");
    showPinGate();
  });

  const btnToggleVideo = document.getElementById("btnToggleVideo");
  function applyVisualSettings() {
    document.documentElement.style.setProperty("--hud-opacity", String(settings.opacity / 100));
    document.documentElement.style.setProperty("--btn-scale", String(settings.scale / 100));
    stageEl.classList.toggle("controller-only", !settings.videoEnabled);
    btnToggleVideo.textContent = settings.videoEnabled ? "画面:开" : "纯控模式";
    btnToggleVideo.classList.toggle("warn-active", !settings.videoEnabled);
    if (!settings.videoEnabled) {
      placeholderEl.classList.remove("hidden");
      placeholderBadge.textContent = "纯控模式（0% 视频采集开销）";
      placeholderTitle.textContent = "已关闭 NVENC 画面推流";
      placeholderDesc.textContent = "可配合 ToDesk 分屏使用，全部键鼠指令仍保持直连。";
    }
    updateConnBadge();
  }

  btnToggleVideo.addEventListener("click", () => {
    settings.videoEnabled = !settings.videoEnabled;
    saveSettings();
    applyVisualSettings();
    if (settings.videoEnabled) {
      startWebRtc();
    } else {
      closeWebRtc(true);
      showToast(privacyEnabled ? "已切至纯控模式，将恢复电脑显示" : "已切至纯控模式并停止电脑视频采集");
    }
  });

  async function requestWakeLock() {
    if ("wakeLock" in navigator) {
      try { wakeLock = await navigator.wakeLock.request("screen"); } catch {}
    }
  }

  document.getElementById("btnFullscreen").addEventListener("click", async () => {
    try {
      if (!document.fullscreenElement) {
        await document.documentElement.requestFullscreen();
        if (screen.orientation && screen.orientation.lock) {
          screen.orientation.lock("landscape").catch(() => {});
        }
        requestWakeLock();
      } else {
        await document.exitFullscreen();
      }
    } catch {
      showToast("请在华为浏览器菜单点击【全屏】或【添加到桌面】");
    }
  });

  // Settings form bindings
  const optAutoSprint = document.getElementById("optAutoSprint");
  const optIjklCamera = document.getElementById("optIjklCamera");
  const optSens = document.getElementById("optSens");
  const optInvertY = document.getElementById("optInvertY");
  const optOpacity = document.getElementById("optOpacity");
  const optScale = document.getElementById("optScale");

  function syncSettingsUI() {
    optAutoSprint.checked = settings.autoSprint;
    optIjklCamera.checked = settings.ijklCamera;
    optSens.value = String(settings.sensitivity);
    document.getElementById("valSens").textContent = String(settings.sensitivity);
    optInvertY.checked = settings.invertY;
    optOpacity.value = String(settings.opacity);
    document.getElementById("valOpacity").textContent = `${settings.opacity}%`;
    optScale.value = String(settings.scale);
    document.getElementById("valScale").textContent = `${settings.scale}%`;
  }

  optAutoSprint.addEventListener("change", () => {
    settings.autoSprint = optAutoSprint.checked;
    saveSettings();
  });
  optIjklCamera.addEventListener("change", () => {
    settings.ijklCamera = optIjklCamera.checked;
    saveSettings();
    renderControls();
  });
  optSens.addEventListener("input", () => {
    settings.sensitivity = Number(optSens.value);
    document.getElementById("valSens").textContent = String(settings.sensitivity);
    saveSettings();
  });
  optInvertY.addEventListener("change", () => {
    settings.invertY = optInvertY.checked;
    saveSettings();
  });
  optOpacity.addEventListener("input", () => {
    settings.opacity = Number(optOpacity.value);
    document.getElementById("valOpacity").textContent = `${settings.opacity}%`;
    saveSettings();
    applyVisualSettings();
  });
  optScale.addEventListener("input", () => {
    settings.scale = Number(optScale.value);
    document.getElementById("valScale").textContent = `${settings.scale}%`;
    saveSettings();
    applyVisualSettings();
  });

  document.getElementById("btnSettingsReset").addEventListener("click", () => {
    settings = cloneObj(DEFAULT_SETTINGS);
    saveSettings();
    syncSettingsUI();
    applyVisualSettings();
    renderControls();
    showToast("已恢复默认设置");
  });

  // Safety release hooks
  window.addEventListener("blur", () => releaseAllInputs("window_blur"));
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) releaseAllInputs("page_hidden");
    else requestWakeLock();
  });
  window.addEventListener("pagehide", () => {
    releaseAllInputs("page_unload");
    closeWebRtc(false);
  });
  window.addEventListener("pageshow", e => {
    if (!e.persisted || !authenticated) return;
    if (!inputWs || inputWs.readyState > WebSocket.OPEN) connectInputWs();
    if (settings.videoEnabled && !webrtcPc) startWebRtc();
  });
  window.addEventListener("contextmenu", (e) => e.preventDefault());

  // Boot
  async function bootAuthenticatedSession() {
    try {
      const kmResp = await fetch("/api/keymap");
      if (kmResp.ok) {
        indexKeymap(await kmResp.json());
      }
    } catch {}
    syncSettingsUI();
    applyVisualSettings();
    renderControls();
    connectInputWs();
    if (!deviceRoute && settings.videoEnabled) {
      startWebRtc();
    }
    requestWakeLock();
  }

  async function checkSession() {
    if (checkingDevice) return;
    checkingDevice = true;
    retryDevice.disabled = true;
    try {
      const resp = await fetch("/api/auth/status", {cache: "no-store"});
      if (!resp.ok) return pauseTablet("unknown");
      const data = await resp.json();
      deviceRoute = data.deviceRoute || null;
      if (deviceRoute && deviceRoute !== "direct") return pauseTablet(deviceRoute);
      if (!data.authenticated && deviceRoute === "direct") {
        const login = await fetch("/api/auth/device", {
          method: "POST", headers: {"X-ViceTouch": "device"}, cache: "no-store"
        });
        const result = await login.json();
        if (!login.ok || !result.ok) return pauseTablet(result.deviceRoute || "unknown");
      } else if (!data.authenticated) {
        return showPinGate();
      }
      authenticated = true;
      pairGateEl.classList.add("hidden");
      await bootAuthenticatedSession();
    } catch {
      pauseTablet("offline");
    } finally {
      checkingDevice = false;
      retryDevice.disabled = false;
    }
  }

  retryDevice.addEventListener("click", checkSession);
  renderPin();
  syncSettingsUI();
  applyVisualSettings();
  checkSession();
})();

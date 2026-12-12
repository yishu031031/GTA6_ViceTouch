(() => {
  "use strict";

  const STORAGE_SETTINGS_KEY = "gta6_matepad_settings_v1";
  const STORAGE_LAYOUT_KEY = "gta6_matepad_layout_v1";

  const DEFAULT_SETTINGS = {
    videoEnabled: true,
    ijklCamera: false,
    sensitivity: 1.6,
    invertY: false,
    opacity: 78,
    scale: 100,
    videoWidth: 1280,
    videoFps: 30,
    videoQuality: 65,
    serverHost: "",
  };

  // Three switchable layouts matching GTA6-LarpCity-Classic.json (45 actions total with Menu drawer)
  // Coordinates are percentage (x%, y%) of viewport so MatePad landscape & split-screen adapt cleanly.
  const DEFAULT_LAYOUTS = {
    onFoot: [
      // Bottom-left: WASD stick
      {
        id: "onFoot_move",
        kind: "stick",
        label: "WASD 移动",
        keys: { up: "KeyW", left: "KeyA", down: "KeyS", right: "KeyD" },
        x: 15,
        y: 72,
      },
      // Top-left: Sprint, Walk, Weapon Wheel, Wheel Panel Chord, Left Fire (3-finger claw)
      { id: "onFoot_sprint", kind: "btn", label: "冲刺", sub: "Shift", token: "ShiftLeft", toggleLock: true, cls: "pill accent", x: 10, y: 26 },
      { id: "onFoot_walk", kind: "btn", label: "慢走", sub: "G", token: "KeyG", toggleLock: true, cls: "pill", x: 10, y: 40 },
      { id: "onFoot_wheel", kind: "drag", label: "武器轮盘", sub: "Tab+滑", token: "Tab", cls: "pill warn", x: 22, y: 26 },
      { id: "onFoot_panel", kind: "chord", label: "换分页", sub: "Tab+Q", chord: ["Tab", "KeyQ"], cls: "pill", x: 22, y: 40 },
      { id: "onFoot_fire_left", kind: "btn", label: "左射击", sub: "LMB", token: "mouseLeft", cls: "primary", x: 32, y: 27 },

      // Top-right: Cover, Melee, Focus, Look Behind, Cycle Up/Down
      { id: "onFoot_cover", kind: "btn", label: "掩体", sub: "Q", token: "KeyQ", cls: "pill", x: 74, y: 22 },
      { id: "onFoot_melee", kind: "btn", label: "近战", sub: "B", token: "KeyB", cls: "pill", x: 84, y: 22 },
      { id: "onFoot_behind", kind: "btn", label: "向后看", sub: "C", token: "KeyC", cls: "pill", x: 93, y: 22 },
      { id: "onFoot_focus", kind: "btn", label: "特殊技", sub: "Caps", token: "CapsLock", cls: "pill warn", x: 74, y: 36 },
      { id: "onFoot_wheelUp", kind: "scroll", label: "上切物", sub: "滚轮▲", delta: 1, cls: "pill", x: 84, y: 36 },
      { id: "onFoot_wheelDown", kind: "scroll", label: "下切物", sub: "滚轮▼", delta: -1, cls: "pill", x: 93, y: 36 },

      // Bottom-right: Fire (hold+aim), Aim (hold+aim), Jump, Crouch/Reload, Interact
      { id: "onFoot_fire", kind: "btn", label: "射击", sub: "左键", token: "mouseLeft", dragLook: true, cls: "large primary", x: 84, y: 66 },
      { id: "onFoot_aim", kind: "btn", label: "瞄准", sub: "右键", token: "mouseRight", dragLook: true, cls: "accent", x: 73, y: 58 },
      { id: "onFoot_jump", kind: "btn", label: "跳跃", sub: "Space", token: "Space", cls: "", x: 93, y: 55 },
      { id: "onFoot_crouch", kind: "btn", label: "蹲/换弹", sub: "Ctrl", token: "ControlLeft", cls: "", x: 73, y: 80 },
      { id: "onFoot_interact", kind: "btn", label: "互动/上车", sub: "F", token: "KeyF", cls: "accent", x: 92, y: 78 },
    ],

    vehicle: [
      // Bottom-left: AD Steering horizontal stick + bike lean
      {
        id: "veh_steer",
        kind: "stick",
        label: "A / D 转向",
        keys: { left: "KeyA", right: "KeyD" },
        horizOnly: true,
        x: 17,
        y: 74,
      },
      { id: "veh_leanF", kind: "btn", label: "前倾", sub: "Shift", token: "ShiftLeft", cls: "pill", x: 11, y: 47 },
      { id: "veh_leanB", kind: "btn", label: "后倾", sub: "Ctrl", token: "ControlLeft", cls: "pill", x: 23, y: 47 },

      // Top-left: Horn, Radio, Lights
      { id: "veh_horn", kind: "btn", label: "鸣笛", sub: "G", token: "KeyG", cls: "pill", x: 10, y: 24 },
      { id: "veh_radio", kind: "btn", label: "电台", sub: "Q", token: "KeyQ", cls: "pill", x: 21, y: 24 },
      { id: "veh_lights", kind: "btn", label: "车灯", sub: "H", token: "KeyH", cls: "pill warn", x: 32, y: 24 },

      // Top-right: Exit, Look Behind, Drive-by Aim & Fire
      { id: "veh_exit", kind: "btn", label: "上下车", sub: "F", token: "KeyF", cls: "pill accent", x: 91, y: 24 },
      { id: "veh_behind", kind: "btn", label: "向后看", sub: "C", token: "KeyC", cls: "pill", x: 80, y: 24 },
      { id: "veh_aim", kind: "btn", label: "车内瞄准", sub: "右键", token: "mouseRight", dragLook: true, cls: "pill", x: 80, y: 39 },
      { id: "veh_fire", kind: "btn", label: "车内射击", sub: "左键", token: "mouseLeft", dragLook: true, cls: "pill primary", x: 91, y: 39 },

      // Bottom-right: Independent Throttle, Brake/Reverse, Handbrake pedals
      { id: "veh_throttle", kind: "btn", label: "油门", sub: "W", token: "KeyW", cls: "pedal accent", x: 91, y: 74 },
      { id: "veh_brake", kind: "btn", label: "刹车/倒车", sub: "S", token: "KeyS", cls: "pedal primary", x: 78, y: 77 },
      { id: "veh_handbrake", kind: "btn", label: "手刹", sub: "Space", token: "Space", cls: "warn", x: 66, y: 79 },
    ],

    flight: [
      // Bottom-left: WASD throttle & yaw stick
      {
        id: "flt_left",
        kind: "stick",
        label: "WASD 升降/偏航",
        keys: { up: "KeyW", left: "KeyA", down: "KeyS", right: "KeyD" },
        x: 16,
        y: 72,
      },
      // Bottom-right: IJKL pitch & roll stick
      {
        id: "flt_right",
        kind: "stick",
        label: "IJKL 俯仰/滚转",
        keys: { up: "KeyI", left: "KeyJ", down: "KeyK", right: "KeyL" },
        x: 84,
        y: 72,
      },
      // Top-left: Landing Gear + Puzzle Left Stick Drag
      { id: "flt_gear", kind: "btn", label: "起落架", sub: "G", token: "KeyG", cls: "pill warn", x: 12, y: 26 },
      { id: "flt_leftDrag", kind: "drag", label: "解谜左摇杆", sub: "侧键4+滑", token: "mouseBack", cls: "pill", x: 25, y: 26 },
      // Top-right: Flight Action (RB/Space), Exit, Puzzle Right Stick Drag
      { id: "flt_action", kind: "btn", label: "飞行动作", sub: "Space", token: "Space", cls: "pill accent", x: 89, y: 26 },
      { id: "flt_rightDrag", kind: "drag", label: "解谜右摇杆", sub: "R+滑", token: "KeyR", cls: "pill", x: 75, y: 26 },
      { id: "flt_exit", kind: "btn", label: "上下载具", sub: "F", token: "KeyF", cls: "pill", x: 89, y: 41 },
    ],
  };

  // Optional IJKL camera fallback stick injected into onFoot/vehicle when enabled
  const IJKL_FALLBACK_CONTROL = {
    id: "cam_ijkl_fallback",
    kind: "stick",
    label: "IJKL 备用视角",
    keys: { up: "KeyI", left: "KeyJ", down: "KeyK", right: "KeyL" },
    x: 59,
    y: 73,
  };

  const MOUSE_TOKENS = new Set([
    "mouseLeft",
    "mouseRight",
    "mouseMiddle",
    "mouseBack",
    "mouseForward",
  ]);

  // -------------------------------------------------------------------------
  // Persistent State
  // -------------------------------------------------------------------------
  let settings = loadJson(STORAGE_SETTINGS_KEY, DEFAULT_SETTINGS);
  let customPositions = loadJson(STORAGE_LAYOUT_KEY, {});
  let currentMode = "onFoot";
  let editMode = false;

  // Ref-counted held inputs so multiple buttons/sticks sharing a key never conflict
  const tokenRefCount = new Map();
  const activeTokensUI = new Set();
  const lockedTokens = new Set();

  // WebSocket state
  let inputWs = null;
  let videoWs = null;
  let inputConnected = false;
  let rttMs = null;
  let videoFpsCount = 0;
  let videoFpsShown = 0;
  let videoHasFrames = false;
  let renderingFrame = false;
  let wakeLock = null;

  // DOM Elements
  const stageEl = document.getElementById("stage");
  const canvasEl = document.getElementById("videoCanvas");
  const ctx2d = canvasEl.getContext("2d", { alpha: false });
  const placeholderEl = document.getElementById("videoPlaceholder");
  const placeholderBadge = document.getElementById("placeholderBadge");
  const placeholderTitle = document.getElementById("placeholderTitle");
  const placeholderDesc = document.getElementById("placeholderDesc");
  const lookPadEl = document.getElementById("lookPad");
  const controlsLayerEl = document.getElementById("controlsLayer");
  const connDotEl = document.getElementById("connDot");
  const connTextEl = document.getElementById("connText");
  const activeKeysBarEl = document.getElementById("activeKeysBar");
  const toastEl = document.getElementById("toast");

  function loadJson(key, fallback) {
    try {
      const raw = localStorage.getItem(key);
      if (!raw) return structuredClone(fallback);
      return Object.assign(structuredClone(fallback), JSON.parse(raw));
    } catch {
      return structuredClone(fallback);
    }
  }

  function saveSettings() {
    try {
      localStorage.setItem(STORAGE_SETTINGS_KEY, JSON.stringify(settings));
    } catch {}
  }

  function savePositions() {
    try {
      localStorage.setItem(STORAGE_LAYOUT_KEY, JSON.stringify(customPositions));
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
  // Input Channel & Safety Release
  // -------------------------------------------------------------------------
  function getTargetHost() {
    const custom = (settings.serverHost || "").trim();
    if (custom) {
      return custom.replace(/^https?:\/\//i, "").replace(/\/.*$/, "");
    }
    return window.location.host;
  }

  function wsUrl(path) {
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    return `${proto}//${getTargetHost()}${path}`;
  }

  function sendInput(payload) {
    if (inputWs && inputWs.readyState === WebSocket.OPEN) {
      inputWs.send(JSON.stringify(payload));
    }
  }

  function pressToken(token) {
    const prev = tokenRefCount.get(token) || 0;
    tokenRefCount.set(token, prev + 1);
    if (prev === 0) {
      if (MOUSE_TOKENS.has(token)) {
        sendInput({ t: "md", b: token });
      } else {
        sendInput({ t: "kd", c: token });
      }
      activeTokensUI.add(token);
      renderActiveChips();
    }
  }

  function releaseToken(token) {
    const prev = tokenRefCount.get(token) || 0;
    if (prev <= 1) {
      tokenRefCount.delete(token);
      if (prev === 1) {
        if (MOUSE_TOKENS.has(token)) {
          sendInput({ t: "mu", b: token });
        } else {
          sendInput({ t: "ku", c: token });
        }
      }
      activeTokensUI.delete(token);
      renderActiveChips();
    } else {
      tokenRefCount.set(token, prev - 1);
    }
  }

  function sendMouseDelta(dx, dy) {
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

  function sendChord(tokens) {
    sendInput({ t: "ch", k: tokens });
  }

  function sendWheel(delta) {
    sendInput({ t: "wh", d: delta });
  }

  function releaseAllInputs(reason) {
    tokenRefCount.clear();
    activeTokensUI.clear();
    lockedTokens.clear();
    document.querySelectorAll(".v-btn.active, .v-btn.locked, .v-stick.active").forEach((el) => {
      el.classList.remove("active", "locked");
    });
    document.querySelectorAll(".stick-knob").forEach((el) => {
      el.style.transform = "translate(0px, 0px)";
    });
    renderActiveChips();
    sendInput({ t: "ra", r: reason || "client_safety" });
  }

  function renderActiveChips() {
    if (activeTokensUI.size === 0) {
      activeKeysBarEl.innerHTML = "";
      return;
    }
    const items = [];
    for (const tok of activeTokensUI) {
      items.push(`<span class="key-chip">${tok.replace(/^Key/, "")}</span>`);
    }
    activeKeysBarEl.innerHTML = items.join("");
  }

  function updateConnBadge() {
    connDotEl.classList.toggle("online", inputConnected);
    if (!inputConnected) {
      connTextEl.textContent = "重连中…";
      return;
    }
    const parts = [];
    if (rttMs !== null) parts.push(`${rttMs}ms`);
    if (settings.videoEnabled && videoFpsShown > 0) parts.push(`${videoFpsShown}fps`);
    else if (!settings.videoEnabled) parts.push("纯控");
    connTextEl.textContent = parts.length ? parts.join(" · ") : "已直连";
  }

  // -------------------------------------------------------------------------
  // WebSocket Connections (Input + Video)
  // -------------------------------------------------------------------------
  let inputReconnectTimer = null;
  function connectInputWs() {
    clearTimeout(inputReconnectTimer);
    if (inputWs) {
      try {
        inputWs.onclose = null;
        inputWs.close();
      } catch {}
    }
    const ws = new WebSocket(wsUrl("/ws/input"));
    inputWs = ws;

    ws.onopen = () => {
      inputConnected = true;
      updateConnBadge();
      showToast("键鼠通道已直连");
    };

    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        if (msg.t === "pong") {
          rttMs = Math.max(0, Math.round(performance.now() - msg.ts));
          updateConnBadge();
        } else if (msg.t === "hello") {
          if (msg.inputBackend === "simulation") {
            placeholderBadge.textContent = "预览/模拟模式（非 Windows）";
          }
        }
      } catch {}
    };

    ws.onclose = () => {
      inputConnected = false;
      rttMs = null;
      tokenRefCount.clear();
      activeTokensUI.clear();
      lockedTokens.clear();
      renderActiveChips();
      updateConnBadge();
      inputReconnectTimer = setTimeout(connectInputWs, 1200);
    };

    ws.onerror = () => {
      try {
        ws.close();
      } catch {}
    };
  }

  let videoReconnectTimer = null;
  function connectVideoWs() {
    clearTimeout(videoReconnectTimer);
    if (videoWs) {
      try {
        videoWs.onclose = null;
        videoWs.close();
      } catch {}
    }
    const ws = new WebSocket(wsUrl("/ws/video"));
    ws.binaryType = "blob";
    videoWs = ws;

    ws.onopen = () => {
      pushVideoConfig();
    };

    ws.onmessage = async (ev) => {
      if (typeof ev.data === "string") {
        try {
          const msg = JSON.parse(ev.data);
          if (msg.t === "vstatus") {
            updatePlaceholderState(msg);
          }
        } catch {}
        return;
      }

      // Binary JPEG frame -> GPU accelerated decode & paint
      if (!settings.videoEnabled) {
        ws.send(JSON.stringify({ t: "ack" }));
        return;
      }
      if (renderingFrame) {
        ws.send(JSON.stringify({ t: "ack" }));
        return;
      }
      renderingFrame = true;
      try {
        const bitmap = await createImageBitmap(ev.data);
        if (canvasEl.width !== bitmap.width || canvasEl.height !== bitmap.height) {
          canvasEl.width = bitmap.width;
          canvasEl.height = bitmap.height;
        }
        ctx2d.drawImage(bitmap, 0, 0);
        bitmap.close();
        videoHasFrames = true;
        videoFpsCount += 1;
        placeholderEl.classList.add("hidden");
      } catch {
      } finally {
        renderingFrame = false;
        if (ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ t: "ack" }));
        }
      }
    };

    ws.onclose = () => {
      videoHasFrames = false;
      videoFpsShown = 0;
      updateConnBadge();
      videoReconnectTimer = setTimeout(connectVideoWs, 1600);
    };

    ws.onerror = () => {
      try {
        ws.close();
      } catch {}
    };
  }

  function pushVideoConfig() {
    if (videoWs && videoWs.readyState === WebSocket.OPEN) {
      videoWs.send(
        JSON.stringify({
          t: "cfg",
          enabled: Boolean(settings.videoEnabled),
          width: Number(settings.videoWidth),
          fps: Number(settings.videoFps),
          quality: Number(settings.videoQuality),
        })
      );
    }
  }

  function updatePlaceholderState(vstatus) {
    if (!settings.videoEnabled) {
      placeholderEl.classList.remove("hidden");
      placeholderBadge.textContent = "纯控制器模式（ToDesk 分屏兼容）";
      placeholderTitle.textContent = "已关闭电脑端视频采集（0% 画面开销）";
      placeholderDesc.textContent = "可将本页面与 ToDesk 配合分屏使用；全部 45 项键鼠指令仍保持毫秒级直连。";
      return;
    }
    if (vstatus && vstatus.backend === "demo" && !vstatus.hasPillow) {
      placeholderEl.classList.remove("hidden");
      placeholderBadge.textContent = "预览模式（未安装 Pillow/mss）";
      placeholderTitle.textContent = "虚拟键鼠已就绪 · 等待 Windows 画面采集";
      placeholderDesc.textContent =
        "在 Windows 电脑运行 start_windows.bat 自动安装 mss 与 Pillow 后，这里将直接铺满 GTA6 实时画面。";
      return;
    }
    if (!videoHasFrames) {
      placeholderEl.classList.remove("hidden");
      placeholderBadge.textContent = "等待首帧画面";
      placeholderTitle.textContent = "正在拉取电脑端 GTA6 实时画面…";
      placeholderDesc.textContent = "支持 720p/1080p 低延迟直推，进入游戏后可点顶部【捕获鼠标】锁定 3D 视角。";
    }
  }

  // Heartbeat ping (every 1s -> keeps watchdog alive & updates RTT/FPS)
  setInterval(() => {
    videoFpsShown = videoFpsCount;
    videoFpsCount = 0;
    if (inputWs && inputWs.readyState === WebSocket.OPEN) {
      sendInput({ t: "ping", ts: performance.now() });
    }
    updateConnBadge();
  }, 1000);

  // -------------------------------------------------------------------------
  // Right-Half Look Pad (Multi-Touch Relative Mouse Delta)
  // -------------------------------------------------------------------------
  const lookPointers = new Map();
  lookPadEl.addEventListener("pointerdown", (e) => {
    if (editMode) return;
    e.preventDefault();
    lookPadEl.setPointerCapture(e.pointerId);
    lookPointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    lookPadEl.classList.add("active");
  });

  lookPadEl.addEventListener("pointermove", (e) => {
    const prev = lookPointers.get(e.pointerId);
    if (!prev) return;
    e.preventDefault();
    const dx = e.clientX - prev.x;
    const dy = e.clientY - prev.y;
    prev.x = e.clientX;
    prev.y = e.clientY;
    sendMouseDelta(dx, dy);
  });

  function endLookPointer(e) {
    if (!lookPointers.has(e.pointerId)) return;
    lookPointers.delete(e.pointerId);
    if (lookPointers.size === 0) {
      lookPadEl.classList.remove("active");
    }
  }
  lookPadEl.addEventListener("pointerup", endLookPointer);
  lookPadEl.addEventListener("pointercancel", endLookPointer);

  // -------------------------------------------------------------------------
  // Control Rendering & Binding (Buttons, Sticks, Drag-Aim, Chords, Scrolls)
  // -------------------------------------------------------------------------
  function getActiveControls() {
    const base = DEFAULT_LAYOUTS[currentMode] ? [...DEFAULT_LAYOUTS[currentMode]] : [];
    if (settings.ijklCamera && (currentMode === "onFoot" || currentMode === "vehicle")) {
      base.push(IJKL_FALLBACK_CONTROL);
    }
    return base;
  }

  function getPos(ctrl) {
    const saved = customPositions[ctrl.id];
    if (saved && typeof saved.x === "number" && typeof saved.y === "number") {
      return saved;
    }
    return { x: ctrl.x, y: ctrl.y };
  }

  function attachEditDrag(el, ctrl) {
    let dragging = false;
    let pointerId = null;

    el.addEventListener("pointerdown", (e) => {
      if (!editMode) return;
      e.preventDefault();
      e.stopPropagation();
      dragging = true;
      pointerId = e.pointerId;
      el.setPointerCapture(e.pointerId);
    });

    el.addEventListener("pointermove", (e) => {
      if (!dragging || e.pointerId !== pointerId) return;
      e.preventDefault();
      const px = Math.max(4, Math.min(96, (e.clientX / window.innerWidth) * 100));
      const py = Math.max(10, Math.min(94, (e.clientY / window.innerHeight) * 100));
      el.style.left = `${px.toFixed(2)}%`;
      el.style.top = `${py.toFixed(2)}%`;
      customPositions[ctrl.id] = { x: Number(px.toFixed(2)), y: Number(py.toFixed(2)) };
    });

    const finish = (e) => {
      if (!dragging || e.pointerId !== pointerId) return;
      dragging = false;
      pointerId = null;
      savePositions();
    };
    el.addEventListener("pointerup", finish);
    el.addEventListener("pointercancel", finish);
  }

  function createButtonElement(ctrl) {
    const el = document.createElement("div");
    el.className = `v-control v-btn ${ctrl.cls || ""}`;
    el.innerHTML = `<span class="lbl">${ctrl.label}</span>${ctrl.sub ? `<span class="sub">${ctrl.sub}</span>` : ""}`;
    const pos = getPos(ctrl);
    el.style.left = `${pos.x}%`;
    el.style.top = `${pos.y}%`;

    attachEditDrag(el, ctrl);

    if (ctrl.kind === "scroll") {
      el.addEventListener("pointerdown", (e) => {
        if (editMode) return;
        e.preventDefault();
        e.stopPropagation();
        el.classList.add("active");
        sendWheel(ctrl.delta);
        setTimeout(() => el.classList.remove("active"), 120);
      });
      return el;
    }

    if (ctrl.kind === "chord") {
      el.addEventListener("pointerdown", (e) => {
        if (editMode) return;
        e.preventDefault();
        e.stopPropagation();
        el.classList.add("active");
        sendChord(ctrl.chord);
        setTimeout(() => el.classList.remove("active"), 160);
      });
      return el;
    }

    // Standard hold/button OR hold+dragLook (aim/fire/weapon wheel/puzzle drag)
    const pointers = new Map();
    let lastTapTime = 0;

    el.addEventListener("pointerdown", (e) => {
      if (editMode) return;
      e.preventDefault();
      e.stopPropagation();
      el.setPointerCapture(e.pointerId);

      // Optional double-tap lock for Sprint / Walk
      if (ctrl.toggleLock && lockedTokens.has(ctrl.token)) {
        lockedTokens.delete(ctrl.token);
        el.classList.remove("locked", "active");
        releaseToken(ctrl.token);
        showToast(`${ctrl.label}已取消锁定`);
        return;
      }

      const now = performance.now();
      const isDoubleTap = ctrl.toggleLock && now - lastTapTime < 300;
      lastTapTime = now;

      pointers.set(e.pointerId, { x: e.clientX, y: e.clientY, lockArmed: isDoubleTap });
      if (pointers.size === 1) {
        pressToken(ctrl.token);
        el.classList.add("active");
      }
    });

    el.addEventListener("pointermove", (e) => {
      const st = pointers.get(e.pointerId);
      if (!st) return;
      if (ctrl.dragLook || ctrl.kind === "drag") {
        e.preventDefault();
        const dx = e.clientX - st.x;
        const dy = e.clientY - st.y;
        st.x = e.clientX;
        st.y = e.clientY;
        sendMouseDelta(dx, dy);
      }
    });

    const endPtr = (e) => {
      const st = pointers.get(e.pointerId);
      if (!st) return;
      pointers.delete(e.pointerId);
      if (pointers.size === 0) {
        if (st.lockArmed && ctrl.toggleLock) {
          lockedTokens.add(ctrl.token);
          el.classList.add("locked");
          showToast(`${ctrl.label}已锁定（再点一次解除）`);
        } else {
          el.classList.remove("active");
          releaseToken(ctrl.token);
        }
      }
    };

    el.addEventListener("pointerup", endPtr);
    el.addEventListener("pointercancel", endPtr);
    return el;
  }

  function createStickElement(ctrl) {
    const el = document.createElement("div");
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
    const pos = getPos(ctrl);
    el.style.left = `${pos.x}%`;
    el.style.top = `${pos.y}%`;

    attachEditDrag(el, ctrl);

    const knob = el.querySelector(".stick-knob");
    const heldDirs = new Set();
    let activePid = null;
    let centerX = 0;
    let centerY = 0;
    const maxRadius = ctrl.horizOnly ? 58 : 52;
    const deadzone = 0.22;

    function syncDirections(nx, ny) {
      const next = new Set();
      if (ctrl.keys.left && nx < -deadzone) next.add(ctrl.keys.left);
      if (ctrl.keys.right && nx > deadzone) next.add(ctrl.keys.right);
      if (!ctrl.horizOnly) {
        if (ctrl.keys.up && ny < -deadzone) next.add(ctrl.keys.up);
        if (ctrl.keys.down && ny > deadzone) next.add(ctrl.keys.down);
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
      syncDirections(dx / maxRadius, dy / maxRadius);
    }

    el.addEventListener("pointerdown", (e) => {
      if (editMode) return;
      e.preventDefault();
      e.stopPropagation();
      if (activePid !== null) return;
      activePid = e.pointerId;
      el.setPointerCapture(e.pointerId);
      const rect = el.getBoundingClientRect();
      centerX = rect.left + rect.width / 2;
      centerY = rect.top + rect.height / 2;
      el.classList.add("active");
      updateStick(e.clientX, e.clientY);
    });

    el.addEventListener("pointermove", (e) => {
      if (e.pointerId !== activePid) return;
      e.preventDefault();
      updateStick(e.clientX, e.clientY);
    });

    const resetStick = (e) => {
      if (e.pointerId !== activePid) return;
      activePid = null;
      el.classList.remove("active");
      knob.style.transform = "translate(0px, 0px)";
      syncDirections(0, 0);
    };
    el.addEventListener("pointerup", resetStick);
    el.addEventListener("pointercancel", resetStick);

    return el;
  }

  function renderControls() {
    controlsLayerEl.innerHTML = "";
    const controls = getActiveControls();
    for (const ctrl of controls) {
      const el = ctrl.kind === "stick" ? createStickElement(ctrl) : createButtonElement(ctrl);
      controlsLayerEl.appendChild(el);
    }
  }

  function switchMode(mode) {
    if (!DEFAULT_LAYOUTS[mode]) return;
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
  // Top Bar, Drawers & Settings Wiring
  // -------------------------------------------------------------------------
  document.querySelectorAll("#topBar [data-mode]").forEach((btn) => {
    btn.addEventListener("click", () => switchMode(btn.dataset.mode));
  });

  // Top bar quick keys (Map / Phone / Pause)
  document.querySelectorAll("#topBar [data-quick-key]").forEach((btn) => {
    const key = btn.dataset.quickKey;
    btn.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      btn.classList.add("pressed");
      pressToken(key);
    });
    const up = () => {
      btn.classList.remove("pressed");
      releaseToken(key);
    };
    btn.addEventListener("pointerup", up);
    btn.addEventListener("pointercancel", up);
  });

  // Menu drawer actions
  document.querySelectorAll("[data-drawer-key]").forEach((btn) => {
    const key = btn.dataset.drawerKey;
    btn.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      btn.classList.add("active");
      pressToken(key);
    });
    const up = () => {
      btn.classList.remove("active");
      releaseToken(key);
    };
    btn.addEventListener("pointerup", up);
    btn.addEventListener("pointercancel", up);
  });

  document.querySelectorAll("[data-drawer-chord]").forEach((btn) => {
    const chord = btn.dataset.drawerChord.split(",");
    btn.addEventListener("click", () => {
      sendChord(chord);
      showToast(`已发送组合键 ${chord.join("+")}`);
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

  document.querySelectorAll(".drawer-backdrop").forEach((backdrop) => {
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) backdrop.classList.remove("open");
    });
  });

  const triggerCapture = () => {
    sendInput({ t: "cap" });
    showToast("已单击电脑屏幕中心以捕获游戏鼠标");
  };
  document.getElementById("btnCaptureMouse").addEventListener("click", triggerCapture);
  document.getElementById("btnDrawerCapture").addEventListener("click", triggerCapture);

  document.getElementById("btnEmergencyRelease").addEventListener("click", () => {
    releaseAllInputs("emergency_button");
    showToast("已释放全部虚拟按键与鼠标键");
  });

  // Video toggle button
  const btnToggleVideo = document.getElementById("btnToggleVideo");
  function applyVisualSettings() {
    document.documentElement.style.setProperty("--hud-opacity", String(settings.opacity / 100));
    document.documentElement.style.setProperty("--btn-scale", String(settings.scale / 100));
    stageEl.classList.toggle("controller-only", !settings.videoEnabled);
    btnToggleVideo.textContent = settings.videoEnabled ? "画面:开" : "纯控模式";
    btnToggleVideo.classList.toggle("warn-active", !settings.videoEnabled);
    updatePlaceholderState(null);
    updateConnBadge();
  }

  btnToggleVideo.addEventListener("click", () => {
    settings.videoEnabled = !settings.videoEnabled;
    document.getElementById("optVideoEnabled").checked = settings.videoEnabled;
    saveSettings();
    applyVisualSettings();
    pushVideoConfig();
    showToast(settings.videoEnabled ? "已开启电脑画面流" : "已切换纯控制器模式（适合 ToDesk 分屏）");
  });

  // Layout edit mode
  function setEditMode(enabled) {
    editMode = enabled;
    if (enabled) releaseAllInputs("edit_layout");
    document.body.classList.toggle("edit-mode", enabled);
    document.getElementById("btnEditLayout").classList.toggle("warn-active", enabled);
  }
  document.getElementById("btnEditLayout").addEventListener("click", () => setEditMode(!editMode));
  document.getElementById("btnDoneEdit").addEventListener("click", () => {
    setEditMode(false);
    showToast("自定义布局已保存");
  });
  document.getElementById("btnResetLayout").addEventListener("click", () => {
    customPositions = {};
    savePositions();
    renderControls();
    showToast("已恢复默认按键布局");
  });

  // Fullscreen & WakeLock
  async function requestWakeLock() {
    if ("wakeLock" in navigator) {
      try {
        wakeLock = await navigator.wakeLock.request("screen");
      } catch {}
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
      showToast("请在华为浏览器菜单中点击【全屏】或【添加到桌面】");
    }
  });

  // Settings form bindings
  const optVideoEnabled = document.getElementById("optVideoEnabled");
  const optIjklCamera = document.getElementById("optIjklCamera");
  const optSens = document.getElementById("optSens");
  const optInvertY = document.getElementById("optInvertY");
  const optOpacity = document.getElementById("optOpacity");
  const optScale = document.getElementById("optScale");
  const optVideoWidth = document.getElementById("optVideoWidth");
  const optVideoFps = document.getElementById("optVideoFps");
  const optVideoQuality = document.getElementById("optVideoQuality");
  const optServerHost = document.getElementById("optServerHost");

  function syncSettingsUI() {
    optVideoEnabled.checked = settings.videoEnabled;
    optIjklCamera.checked = settings.ijklCamera;
    optSens.value = String(settings.sensitivity);
    document.getElementById("valSens").textContent = String(settings.sensitivity);
    optInvertY.checked = settings.invertY;
    optOpacity.value = String(settings.opacity);
    document.getElementById("valOpacity").textContent = `${settings.opacity}%`;
    optScale.value = String(settings.scale);
    document.getElementById("valScale").textContent = `${settings.scale}%`;
    optVideoWidth.value = String(settings.videoWidth);
    document.getElementById("valWidth").textContent = `${settings.videoWidth}px`;
    optVideoFps.value = String(settings.videoFps);
    optVideoQuality.value = String(settings.videoQuality);
    document.getElementById("valFpsQ").textContent = `${settings.videoFps}fps / Q${settings.videoQuality}`;
    optServerHost.value = settings.serverHost || "";
  }

  optVideoEnabled.addEventListener("change", () => {
    settings.videoEnabled = optVideoEnabled.checked;
    saveSettings();
    applyVisualSettings();
    pushVideoConfig();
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

  const onVideoCfgChange = () => {
    settings.videoWidth = Number(optVideoWidth.value);
    settings.videoFps = Number(optVideoFps.value);
    settings.videoQuality = Number(optVideoQuality.value);
    document.getElementById("valWidth").textContent = `${settings.videoWidth}px`;
    document.getElementById("valFpsQ").textContent = `${settings.videoFps}fps / Q${settings.videoQuality}`;
    saveSettings();
    pushVideoConfig();
  };
  optVideoWidth.addEventListener("change", onVideoCfgChange);
  optVideoFps.addEventListener("change", onVideoCfgChange);
  optVideoQuality.addEventListener("change", onVideoCfgChange);

  document.getElementById("btnApplyHost").addEventListener("click", () => {
    settings.serverHost = optServerHost.value.trim();
    saveSettings();
    connectInputWs();
    connectVideoWs();
    showToast(`正在直连 ${getTargetHost()}`);
  });

  document.getElementById("btnSettingsReset").addEventListener("click", () => {
    settings = structuredClone(DEFAULT_SETTINGS);
    customPositions = {};
    saveSettings();
    savePositions();
    syncSettingsUI();
    applyVisualSettings();
    renderControls();
    pushVideoConfig();
    showToast("已重置全部设置与布局");
  });

  // Safety hooks on blur / app switch / page unload
  window.addEventListener("blur", () => releaseAllInputs("window_blur"));
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      releaseAllInputs("page_hidden");
    } else {
      requestWakeLock();
    }
  });
  window.addEventListener("beforeunload", () => releaseAllInputs("page_unload"));
  window.addEventListener("contextmenu", (e) => e.preventDefault());

  // Boot
  syncSettingsUI();
  applyVisualSettings();
  renderControls();
  connectInputWs();
  connectVideoWs();
  requestWakeLock();
})();

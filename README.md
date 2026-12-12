# GTA6 · ViceTouch Lite（华为 MatePad HarmonyOS 5.1 极简流畅版）

专注单一目标：**让华为 MatePad（HarmonyOS 5.1）全屏流畅游玩 Windows 电脑上的 GTA6（LarpCity Classic PC）**。

## 技术路线
```text
LarpCity 游戏窗口 (2560×1440)
  ↓ FFmpeg 9.0.2 gfxcapture (上限 60fps，缩放至 1280×720)
  ↓ RTX 5060 Ti h264_nvenc (P2 / ULL / 4Mbps / B帧=0 / GOP=30 / 30fps)
  ↓ MediaMTX (RTSP & WebRTC HTTP 仅绑定 127.0.0.1，ICE 端口 8189)
  ↓ Python 服务端鉴权 WHEP 代理 (:8765) + SendInput + 焦点保护
  ↓ 华为 MatePad 浏览器原生 <video> WebRTC 硬件解码 + 半透明双指触控叠层
```

## 核心亮点
1. **硬件编码零 CPU 压图**：直接复用系统已有 `imageio_ffmpeg` 9.0.2 的 `gfxcapture` + `h264_nvenc`，对 98% 负载的 3D 渲染影响极小，码率仅 **4 Mbps**。
2. **安全配对 + 焦点保护 + 防卡键**：
   - 启动生成 **6 位一次性配对码**（不出现在 URL 中），认证后通过 `HttpOnly` Cookie 同时保护 WebRTC 视频信令与 `/ws/input` 键鼠通道；
   - **单一活跃控制器租约**：新设备接入自动释放旧端按键，防止多端冲突；
   - **焦点保护（Focus Guard）**：仅当 `larp.exe` 在前台时注入按键，切出游戏立即停控并释放全部按键，平板顶部支持一键「切回 GTA6」；
   - 断线、切后台、切换模式或 2.5 秒失联自动松开全部按键。
3. **双指流畅操作（HarmonyOS 5.1 适配）**：
   - 步行左摇杆外推到底 **自动冲刺（Shift）**；
   - 驾驶 **油门（W）按住可直接拖动转视角**，向上滑出即可 **定速巡航锁定**（点油门或踩刹车解除）；
   - 左右边缘预留安全边距防止触发鸿蒙侧滑返回，控件采用 `vmin` 响应式缩放不重叠；
   - 仍保留顶部「画面:开 / 纯控模式」一键切换（随时停流零开销配合 ToDesk）。

## 启动步骤（务必在游戏所在的 Windows 交互式桌面会话运行）
1. 放行 Windows 防火墙端口：`TCP 8765` 与 `UDP/TCP 8189`；
2. 双击 [`start_windows.bat`](start_windows.bat)（首次自动下载单文件 `bin/mediamtx.exe` 并自动发现本机 FFmpeg 9.0.2）；
3. 查看控制台打印的 **6 位配对码** 与直连地址（如 `http://100.72.140.74:8765`）；
4. 在华为 MatePad 浏览器打开该地址 → 输入 6 位配对码 → 点击顶部 **【全屏】** → 点击 **【捕获鼠标】** 即可流畅开玩！

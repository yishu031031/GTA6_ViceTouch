<div align="center">

![GTA6 ViceTouch Lite](docs/banner.svg)

<br/>

**专为华为 MatePad（HarmonyOS 5.1）打造的 GTA6（LarpCity Classic PC）全屏低延迟画面直推与多点触控虚拟键鼠**

[![Release](https://img.shields.io/badge/GTA6-ViceTouch_Lite-ff4d94?style=for-the-badge)](https://github.com/yishu031031/GTA6_ViceTouch)
[![Video](https://img.shields.io/badge/NVENC-H.264_WebRTC_720p30-2ee6c5?style=for-the-badge&logo=nvidia&logoColor=white)](#三低延迟硬件编码管线)
[![Input](https://img.shields.io/badge/Input-Win32_SendInput_45_Actions-ffb02e?style=for-the-badge)](#四双指流畅操控设计)
[![Client](https://img.shields.io/badge/Client-MatePad_HarmonyOS_5.1_PWA-4cc9f0?style=for-the-badge)](#六快速开始3-步开玩)
[![Deps](https://img.shields.io/badge/Python_Core-Zero_Third--Party_Deps-8b5cf6?style=for-the-badge)](#七项目结构)

<p>
  <a href="#一视觉效果与三大模式">视觉效果</a> ·
  <a href="#二为什么做-vicetouch-lite">核心特性</a> ·
  <a href="#三低延迟硬件编码管线">架构与参数</a> ·
  <a href="#四双指流畅操控设计">双指手感</a> ·
  <a href="#五安全与防误触设计">安全机制</a> ·
  <a href="#六快速开始3-步开玩">快速开始</a> ·
  <a href="#八常见问题排查">常见问题</a>
</p>

<br/>

<img src="docs/images/hero-showcase.jpg" alt="GTA6 ViceTouch on MatePad" width="960"/>

</div>

---

## 一、视觉效果与三大模式

> 一键切换 **步行 / 驾驶 / 飞行** 三套专属半透明玻璃态触控界面，原生 `<video>` WebRTC 铺满整块 MatePad 屏幕。

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/images/mode-onfoot.jpg" alt="步行与动作模式" width="100%"/><br/>
      <b>🏃 步行与动作模式（On-Foot）</b><br/>
      <sub>左下 WASD 摇杆 + 外环自动冲刺 · 右侧射击/瞄准按住同时滑动微调准星</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/images/mode-driving.jpg" alt="驾车与骑行模式" width="100%"/><br/>
      <b>🚗 驾车与骑行模式（Driving）</b><br/>
      <sub>左下 A/D 横向转向 · 右下油门按住滑视角 + 上滑锁定定速巡航 · 独立刹车/手刹</sub>
    </td>
  </tr>
  <tr>
    <td colspan="2" align="center">
      <img src="docs/images/mode-flight.jpg" alt="飞行与解谜模式" width="76%"/><br/>
      <b>✈️ 飞行与解谜模式（Flight &amp; Puzzle）</b><br/>
      <sub>左下 WASD（升降/偏航）+ 右下 IJKL（俯仰/滚转）双摇杆 · 顶部起落架与飞行动作</sub>
    </td>
  </tr>
</table>

---

## 二、为什么做 ViceTouch Lite？

在 **HarmonyOS 5.x（纯血鸿蒙）** 的华为 MatePad 上，跨应用透明全局悬浮窗（`SYSTEM_FLOAT_WINDOW`）属于受限 ACL 权限，无法直接在 ToDesk 上方叠加透明多点触控按键；而传统 CPU 截屏压 JPEG 又会抢占 PC 游戏帧率并撑爆带宽。

**ViceTouch Lite** 采用一条极简、实机验证过的硬核路线：

> **RTX 独立硬件编码（NVENC）+ MediaMTX WebRTC 原生 `<video>` 硬解 + 半透明多点触控叠层一体化全屏**

| 维度 | 传统远程 / CPU 推流 | ViceTouch Lite |
| :--- | :--- | :--- |
| **平板画面体验** | 分屏缩小画面，无法透明叠层 | **全屏原生 `<video>` 硬解 + 半透明手游按键** |
| **电脑性能开销** | CPU 缩放 + JPEG 压图，拖慢游戏帧率 | **`gfxcapture` 锁窗口 + RTX `h264_nvenc`，几乎不抢 3D 渲染** |
| **网络带宽需求** | 720p JPEG 需 15–25 Mbps | **H.264 4 Mbps（局域网 & Tailscale 均流畅）** |
| **多指游戏操作** | 单指模拟鼠标，无法同时开车+看视角 | **全多点触控 + 自动冲刺 + 油门滑视角/定速巡航** |
| **电脑操作安全** | 裸奔端口 / 切出游戏乱点桌面 | **6 位一次性配对码 + `HttpOnly` Cookie + 前台窗口焦点保护** |

---

## 三、低延迟硬件编码管线

```mermaid
flowchart LR
    G["🎮 GTA6 · LarpCity<br/>2560×1440 (Session 1)"] -->|gfxcapture 窗口采集<br/>上限 60fps| F["⚡ FFmpeg 9.0.2<br/>缩放 1280×720<br/>h264_nvenc P2 ULL 4M"]
    F -->|RTSP TCP<br/>127.0.0.1:8554| M["📡 MediaMTX<br/>HTTP 仅绑 127.0.0.1:8889<br/>ICE UDP/TCP :8189"]
    M <-->|鉴权 WHEP 代理| S["🛡️ ViceTouch Lite Server<br/>:8765 · Python Stdlib<br/>PIN Cookie + Focus Guard"]
    S -->|Win32 SendInput<br/>硬件扫描码 + 相对鼠标| G
    S <-->|WebSocket 键鼠<br/>+ WHEP 信令| P["📱 华为 MatePad<br/>HarmonyOS 5.1 浏览器<br/>全屏 WebRTC + 多点触控"]
    M -.->|WebRTC H.264 媒体流<br/>UDP/TCP :8189| P

    style G fill:#16243a,stroke:#ff4d94,color:#eef6ff
    style F fill:#142838,stroke:#2ee6c5,color:#eef6ff
    style M fill:#1b1f3a,stroke:#8b5cf6,color:#eef6ff
    style S fill:#1d2a38,stroke:#ffb02e,color:#eef6ff
    style P fill:#102a2e,stroke:#2ee6c5,color:#eef6ff
```

### 实机验证首版推流参数（RTX 5060 Ti 实测）

| 参数项 | 推荐配置 | 说明 |
| :--- | :--- | :--- |
| **采集源** | `gfxcapture`（`window_exe=(?i)^larp\.exe$`） | 精准锁定游戏窗口，避免桌面隐私画面泄露 |
| **采集上限 / 输出帧率** | `60 FPS` 采集上限 → `30 FPS` 输出 | 贴合实机游戏帧率，稳定流畅不抖动 |
| **分辨率 / 码率** | `1280×720` · `4 Mbps` CBR | 清晰度与低延迟的最佳平衡点 |
| **编码器参数** | `h264_nvenc` · `preset=p2` · `tune=ull` · `bf=0` · `g=30` · `zerolatency=1` | 零 B 帧缓冲，专为交互式游戏打造 |
| **MediaMTX 传输** | `UDP + TCP :8189` + 自动注入 Tailscale / LAN IP | 局域网与 Tailscale 均可自动完成 ICE 建链 |

---

## 四、双指流畅操控设计

完整加载 [`config/GTA6-LarpCity-Classic.json`](config/GTA6-LarpCity-Classic.json) 全部 **45 项 Classic PC 键鼠映射**（单一配置源），针对 MatePad 触控屏做了深度人机优化：

* **🏃 步行模式（两根大拇指搞定跑、跳、瞄、打）**
  * **左摇杆外推自动冲刺**：推到底（>84% 半径）自动叠加 `Shift` 冲刺，回拉平滑松开，省出一根手指；
  * **射击 / 瞄准按住同时滑视角**：按住 `射击(LMB)` 或 `瞄准(RMB)` 不松手，拖动同一根拇指即可微调准星；
  * **武器轮盘与组合键**：按住 `武器轮盘(Tab)` 滑动选枪，独立 `换分页(Tab+Q)`、`滚轮▲/▼` 切物。
* **🚗 驾驶模式（双指边开车边环顾风景）**
  * **左手 `A / D` 独立转向摇杆** + 摩托车 `前倾(Shift)` / `后倾(Ctrl)`；
  * **右手 `油门(W)` 集成双绝技**：
    * 按住油门直接**左右拖动即可转动视角**；
    * 按住油门**向上滑出即锁定定速巡航**（再点油门或踩 `刹车(S)` 秒解除）；
  * 独立 `刹车/倒车(S)`、`手刹(Space)`、`上下车(F)`、`向后看(C)`、`鸣笛(G)`、`电台(Q)`、`车灯(H)`。
* **✈️ 飞行与解谜模式**
  * 左下 `WASD`（升降/偏航）+ 右下 `IJKL`（俯仰/滚转）双摇杆；
  * 内置 `解谜左摇杆(侧键4+滑)` 与 `解谜右摇杆(R+滑)` 专属拖动触控板。
* **📱 HarmonyOS 5.1 专项适配**
  * 左右边缘自动预留安全边距，**防止拉摇杆时误触发鸿蒙侧滑返回手势**；
  * 全控件基于 `vmin` 响应式缩放，横屏全屏与分屏均不重叠；
  * 顶部一键切换 **【画面:开 / 纯控模式】**（关闭画面即停止电脑采集，零开销配合 ToDesk 分屏）；
  * 设置内支持一键开启 **右侧 `IJKL` 备用镜头摇杆**。

---

## 五、安全与防误触设计

1. **6 位一次性配对码（无 URL Token 泄露）**
   * 每次配对成功后自动更换配对码，旧设备的会话随即失效。最新配对码保存在 `runtime/pairing_code.txt`。
   * 网页用 `HttpOnly`、`SameSite=Strict` 会话 Cookie 访问视频信令与键鼠通道。仅在可信局域网或加密组网上使用，避免将 HTTP 服务暴露到公网。
   * RTSP 和 WebRTC 信令服务只监听本机。MoQ 已禁用。捕获游戏窗口失败时停止推流，不会自动切到桌面。
2. **游戏窗口焦点保护（Focus Guard）**
   * Windows 注入前实时校验前台进程是否为 `larp.exe`；一旦切出游戏（例如弹回桌面或聊天窗口），**自动暂停按键注入并释放全部已按下按键**；
   * 点击 **切回游戏并操控** 后等待前台确认。失焦时首次点触只尝试恢复焦点，避免在桌面误操作。
3. **单一控制权租约 + 多重防卡键**
   * 新设备接管控制权时自动释放旧连接按键，杜绝多标签页冲突；
   * 切换模式、浏览器切后台、断线或 2.5 秒心跳超时均自动触发全键安全释放。

---

## 六、快速开始（3 步开玩）

### 第 1 步：在 Windows 电脑准备环境
* 确保已安装 Python 3.10+（推荐 Miniconda；自动复用 `imageio_ffmpeg` 内置的 FFmpeg 9.0.2 或系统 PATH 中的 FFmpeg 9+）；
* 克隆仓库到本地目录：
  ```bash
  git clone https://github.com/yishu031031/GTA6_ViceTouch.git
  cd GTA6_ViceTouch
  ```
* 在 Windows 防火墙中按网卡限制访问来源。仅允许受信任的 Wi-Fi 子网与 Tailscale 设备访问 Python 的 TCP 8765 和 MediaMTX 的 UDP/TCP 8189。

### 第 2 步：在游戏所在的交互式桌面（Session 1）启动服务
> ⚠️ **重要**：请直接在本机桌面（或交互式桌面会话 Session 1）运行，切勿在无桌面的纯 SSH Session 0 中直接拉起，否则无法捕获窗口或注入输入。

双击运行：
```bat
start_windows.bat
```
首次运行会自动准备 `bin\mediamtx.exe`。每次配对请在电脑上查看 `runtime/pairing_code.txt`。控制台直连地址示例如下。
```text
  -> http://192.168.x.x:8765 (局域网，推荐最低延迟)
  -> http://100.x.y.z:8765   (Tailscale 异地访问)
```

### 第 3 步：在华为 MatePad（HarmonyOS 5.1）全屏开玩
1. 用平板浏览器打开对应地址。默认输入 **6 位配对码**。已在电脑上登记的 Tailscale 设备可按下文免码进入。
2. 点击顶部 **【全屏】**（建议同时在浏览器菜单点 **【添加到桌面】**，之后像独立 App 一样横屏全屏启动）；
3. 建议在游戏里按 `Alt + Enter` 设为**无边框窗口**并切为**英文输入法**，最后点一次平板顶部 **【捕获鼠标】** 锁定 3D 视角即可畅玩！

---

## 七、项目结构

```text
GTA6_ViceTouch (main)
├── config/
│   ├── GTA6-LarpCity-Classic.json   # 45 项 Classic PC 键鼠单一配置源
│   └── GTA6-LarpCity-Classic.html   # 键鼠速查表（平板菜单内可直接查阅）
├── docs/
│   ├── banner.svg                   # 项目霓虹主题横幅
│   └── images/                      # 主视觉图与步行/驾驶/飞行三大模式展示图
├── server/
│   ├── app.py                       # 主服务端（鉴权、WHEP 代理、单控租约、看门狗）
│   ├── auth.py                      # 6 位配对码、防爆破限流与 HttpOnly Cookie 管理
│   ├── trusted_device.py            # 可选的本机设备绑定和直连检查
│   ├── focus_guard.py               # Win32 前台窗口焦点保护与一键切回游戏
│   ├── keymap.py                    # KeyboardEvent.code → Win32 硬件扫描码映射表
│   ├── media_pipeline.py            # FFmpeg gfxcapture NVENC + MediaMTX 进程编排
│   ├── win_input.py                 # Win32 SendInput 硬件扫描码注入与防卡键状态机
│   └── ws_http.py                   # 零第三方依赖 asyncio HTTP/1.1 + RFC6455 WebSocket
├── web/
│   ├── index.html                   # MatePad PWA 页面（配对页 + WebRTC + 叠层 HUD）
│   ├── styles.css                   # 响应式 vmin 玻璃态样式 + 鸿蒙边缘安全区
│   ├── app.js                       # WebRTC 播放器、多点触控、自动冲刺、油门巡航
│   ├── manifest.webmanifest         # PWA 横屏全屏安装清单
│   └── icon.svg                     # 桌面快捷方式图标
├── tests/
│   └── test_bridge.py               # 单元测试 + 鉴权/焦点保护/WebSocket 端到端测试
└── start_windows.bat                # Windows 交互桌面一键启动脚本
```

---

### 触控与延迟验证

- 按住油门横滑可看向两侧。直接向上滑到出现“松手锁定”后抬指锁定油门。刹车、系统中断手势或切换布局都会取消待锁定操作。
- 网页顶部的毫秒数为控制通道的往返时间。端到端延迟还包括游戏渲染、编码、网络、视频缓冲、解码和屏幕显示。
- 默认将 D3D11 游戏窗口纹理交给 NVENC 编码。在不支持直接传输的设备上，可在启动命令中加 `--compat-video`。该模式仍然只采集游戏窗口。
- 控制器断开约 10 秒后自动停流。退出配对时立即请求停流。再次连接时自动启动。
- 在仓库根目录用 `python -m unittest discover -s tests` 运行服务端测试。安装开发依赖 `playwright-core` 后，可用 `node tests/controller.cjs` 在本机 Chrome 中模拟触控。测试使用模拟网络，不向游戏发送按键。若 Chrome 位于非默认路径，设置 `CHROME_PATH`。

## 八、常见问题排查

<details>
<summary><b>1. 画面一直停在“连接中”或显示黑屏？</b></summary>

1. 确认服务是在 **Windows 交互式桌面 Session 1** 运行（而非 SSH Session 0）。
2. 确认 Windows 防火墙已放行 **UDP/TCP `8189`**（WebRTC 媒体端口）和 **TCP `8765`**。
3. 确认游戏 `larp.exe` 已启动且处于窗口/无边框窗口模式；查看 `runtime/ffmpeg.log` 和 `runtime/mediamtx.log` 获取实时日志。

</details>

<details>
<summary><b>2. 平板按按键没反应，顶部出现黄色提示条？</b></summary>

画面采集不依赖窗口焦点，但操控要求游戏在前台。点击 **切回游戏并操控**，看到切回成功后重新操作。若 Windows 拒绝切换，可在电脑或 ToDesk 激活游戏。首次按键或滚轮操作成功提交给 Windows 时，平板会提示“电脑已接收操作”。

</details>

<details>
<summary><b>3. 右半屏滑动无法转动 3D 视角？</b></summary>

1. 进入游戏画面后，先点一次顶部 **【捕获鼠标】**（单击游戏窗口中心让 LarpCity 捕获光标）。
2. 如误按 `F10` 打开了设置菜单释放了鼠标，再点一次菜单里的 `F10` 关闭即可。
3. 也可在平板 **【设置】** 中开启 **【备用右侧 IJKL 镜头摇杆】** 兜底。

</details>

<details>
<summary><b>4. 走 Tailscale 时感觉延迟较高？</b></summary>

如果电脑与 MatePad 在同一个家庭 Wi-Fi 下，**优先访问局域网 IP（如 `http://192.168.x.x:8765`）**；外出走 Tailscale 时若经过 DERP 中继，延迟取决于中继节点质量。

</details>

---

<div align="center">

**运行自动化测试**

```bash
python -m unittest discover -s tests -v
```

<sub>Built for smooth couch-gaming on Huawei MatePad · Powered by NVENC + WebRTC + Win32 SendInput</sub>

</div>


### 单台平板免码与直连检查

默认使用六位配对码。可在 Windows 端为同账号的一台设备启用免码。先用 Tailscale 设备列表和本机 CLI 的 whois 核实设备归属。仅在本机创建 `runtime/trusted_device.json`，重启 Lite 生效。删除此文件并重启即可撤销。该文件不应提交到仓库。

| 字段 | 取值 |
|---|---|
| peer_ip | 平板的 Tailscale IPv4 |
| local_ip | 电脑的 Tailscale IPv4 |
| stable_id | 已核实平板的 Node.StableID 字符串 |
| user_id | Node.User 转成的十进制字符串，必须与电脑属于同一用户 |
| cli | 电脑上受信任的 tailscale.exe 的绝对路径，建议使用 JSON 序列化生成 |
| privacy_screen | 可选布尔值。设为 true 开启受信任平板的自动隐私屏，默认关闭 |
| sleep_displays_on_exit | 可选布尔值。设为 true 开启退出熄屏，须同时启用 privacy_screen。默认关闭 |

使用电脑的 Tailscale IPv4 和服务端口访问。服务端检查实际连接地址、设备标识和用户身份，并将会话绑定到来源地址。使用普通局域网地址或其他设备访问仍需配对。若平板删除后重新入网或地址有变，需重新核实绑定。

页面显示“当前为中继连接”或“等待平板直连”时，保持 Tailscale 在线，稍后点 **重新检查直连**。连接期间约每 0.65 秒检查一次本机状态。检测到中继、离线或状态不可用时释放按键、停止画面并断开控制。状态变化与实际停流之间有检测延迟。此设置不改变 Tailscale 的协商方式或中继节点选择，也不能保证网络路径的地理位置。


### Windows 自动隐私屏

在本机的 runtime/trusted_device.json 中启用 privacy_screen 并重启 Lite。只有已登记的平板通过直连、完成 WebRTC 协商并实际播放画面，才会遮住 Windows 普通桌面的所有显示器。仅打开网页、输入配对码的其他设备和纯控模式不会启动遮挡。平板上出现「隐私屏」表示已收到电脑的遮挡确认，「待遮挡」期间不要假定本地画面已隐藏。

- 在平板点击「菜单 → 结束游玩」可断开操控。若已启用退出熄屏并播放过游戏视频，程序会先释放按键，立即请求 Windows 关闭所有显示器。电脑和游戏继续运行。未启用时仅移除遮罩。
- 切换到纯控模式、按本机紧急恢复键或停止服务只会移除遮罩，不触发熄屏。仅访问网页或未播放视频时退出也不会触发熄屏。
- 连接意外中断、退回中继或不再播放有效画面时，保留遮挡 30 秒。期间恢复直连并播放画面可继续遮挡。到期仍未恢复播放时，按退出熄屏设置处理。直接关闭浏览器也可能触发这段等待。
- 在台式机键盘按 **Ctrl + Alt + Shift + F11** 可紧急恢复显示并停止当前平板的控制及视频。如果快捷键无法注册或遮挡窗口创建失败，服务会暂停平板会话并提示错误。
- 熄屏只向 Windows 发出一次显示器电源请求，不更改系统电源计划。等待系统确认时保持遮挡。移动鼠标或按键可唤醒显示器，系统未确认熄屏时也可通过键鼠输入恢复显示。
- 遮罩不抢游戏焦点，不锁定本机输入，也不关闭显示器电源。系统安全桌面、锁屏、独占全屏、部分系统浮窗和其他远程桌面软件可能不受遮挡。请使用窗口或无边框模式，首次使用时在本机确认效果。

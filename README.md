# GTA6 · LarpCity 华为 MatePad 虚拟键鼠（HarmonyOS 5.1 方案一）

面向 **华为 MatePad（HarmonyOS 5.1）+ Windows PC（LarpCity v1.3.1-rc.4 · Classic PC 预设）** 的一体化全屏透明虚拟键鼠与低延迟直连控制台。

由于 HarmonyOS 5.x 将跨应用透明全局悬浮窗（`SYSTEM_FLOAT_WINDOW`）列为企业受限 ACL 权限，本项目采用 **方案一（画面 + 半透明多点触控虚拟键鼠一体化全屏直连）**，同时内置 **「纯控制器模式」** 开关，可随时关闭视频流、零开销配合 ToDesk 分屏使用。

---

## 核心特性

1. **100% 覆盖 `GTA6-LarpCity-Classic.json` 全部 45 项映射**
   - **步行模式（15 项）**：左下 `WASD` 八向摇杆、右半屏相对鼠标视角、`冲刺(Shift)`/`慢走(G)`（支持双击锁定）、`射击`/`瞄准`（按住同时可滑动微调准星）、`跳跃`、`蹲/换弹`、`互动/上车`、`掩体`、`近战`、`特殊技`、`武器轮盘(Tab+滑动)`、`轮盘分页(Tab+Q)`、`滚轮上下切物`。
   - **驾驶模式（10 项）**：左下 `A/D` 独立转向摇杆 + 摩托车 `前倾/后倾`、右下独立长按 `油门(W)` / `刹车倒车(S)` / `手刹(Space)`、`上下车`、`鸣笛`、`电台`、`车灯`、`向后看`、`车内射击/瞄准`、右屏环顾视角。
   - **飞行与解谜模式（8 项）**：左下 `WASD`（升降/偏航）+ 右下 `IJKL`（俯仰/滚转）双摇杆、`起落架(G)`、`飞行动作(Space)`、`解谜左摇杆(侧键4+滑)`、`解谜右摇杆(R+滑)`。
   - **通用与菜单（12 项）**：顶部快捷 `地图(M)` / `手机(T)` / `暂停(Esc)` / `捕获鼠标`；菜单抽屉内置十字键 `↑↓←→`、`Enter`、`Backspace`、`F7`、`F9`、`F10`、`Alt+Enter` 无边框切换；设置里支持一键开启 **右侧 `IJKL` 备用镜头摇杆**。
2. **硬件扫描码 `SendInput` + 防卡键安全机制**
   - Windows 端通过原生 `ctypes` 调用 `user32.SendInput`，发送硬件扫描码（`KEYEVENTF_SCANCODE` + 扩展键标志）与相对鼠标位移（带亚像素小数累加，微操瞄准不丢像素）。
   - 切换模式、切出浏览器、锁屏、断线或心跳超时 2.5 秒时，**自动释放所有已按下键盘键与鼠标键**，杜绝卡键。
3. **一体化低延迟画面 + 纯控制器模式一键切换**
   - 支持 `dxcam`（DXGI）→ `mss` 自动回退，采用最新帧零堆积 ACK 背压机制。
   - 顶部一键点 **【画面:开 / 纯控模式】**：关闭画面后电脑端立刻停止采集（0% CPU/GPU 开销），可直接与 ToDesk 分屏配合使用。
4. **可视化拖拽布局**
   - 点击顶部 **【调布局】** 即可直接拖拽任意摇杆与按键位置，并可在 **【设置】** 中调节按键缩放、透明度、视角灵敏度、Y 轴反转、分辨率与帧率（自动保存在平板本地）。

---

## 快速上手（Windows 电脑 + 华为 MatePad）

### 第一步：在 Windows 电脑启动直连服务
1. 将本文件夹整个复制到运行 GTA6 的 Windows 电脑上。
2. 双击运行 **[`start_windows.bat`](start_windows.bat)**（首次运行会自动安装 `mss` 和 `Pillow`，并在控制台打印电脑的局域网/组网直连地址，例如 `http://192.168.1.100:8765`）。
   - 如弹出 Windows 防火墙提示，请点击 **【允许访问】**。
   - 如希望获得最高采集帧率，可在 `.venv` 中额外安装可选依赖：`pip install dxcam`。
   - 如需打包成无需 Python 的单文件 `.exe`，可在 Windows 上双击 **[`build_exe.bat`](build_exe.bat)**。
3. 启动 GTA6（LarpCity），建议按 **`Alt + Enter`** 设为**无边框窗口**并将 Windows 输入法切到**英文键盘**（避免按 `Shift` 冲刺触发中文输入法）。

### 第二步：在华为 MatePad（HarmonyOS 5.1）打开虚拟键鼠
1. 确保 MatePad 与 Windows 电脑直连可达：
   - **同局域网**：直接输入控制台打印的 `http://192.168.x.x:8765`。
   - **外出异地直连**：在电脑与 MatePad 上启用 Tailscale / ZeroTier 等异地组网后，直接访问电脑的组网 IP（如 `http://100.x.y.z:8765`），或直接在网页 **【设置 → 直连服务器地址】** 中填写切换。
2. 用华为自带浏览器打开地址后，点击顶部 **【全屏】**（或在浏览器菜单中选择 **【添加到桌面】**，之后可像独立全屏 App 一样横屏启动）。
3. 进入游戏画面后，点击顶部 **【捕获鼠标】** 单击游戏窗口中心即可锁定 3D 视角开始游玩！

---

## 项目结构

```text
├── config/
│   ├── GTA6-LarpCity-Classic.json   # 45 项 Classic PC 键鼠配置源
│   └── GTA6-LarpCity-Classic.html   # 键鼠速查表（网页菜单内可直接查看）
├── server/
│   ├── keymap.py                    # KeyboardEvent.code -> Win32 VK/ScanCode 映射与校验
│   ├── win_input.py                 # Win32 SendInput 硬件扫描码注入 + 模拟后端 + 防卡键状态机
│   ├── video_stream.py              # DXGI(dxcam) / mss 低延迟按需画面采集器
│   ├── ws_http.py                   # 零第三方依赖 asyncio HTTP/1.1 + RFC6455 WebSocket 引擎
│   └── app.py                       # 主服务端入口（单端口 8765）
├── web/
│   ├── index.html                   # MatePad 全屏 PWA 页面
│   ├── styles.css                   # 半透明玻璃态 HUD 与多模式样式
│   ├── app.js                       # 多点触控引擎、双视角、布局编辑器与流媒体渲染
│   ├── manifest.webmanifest         # PWA 横屏全屏清单
│   └── icon.svg                     # 桌面快捷方式图标
├── tests/
│   └── test_bridge.py               # 自动化单元测试与 WebSocket 端到端集成测试
├── start_windows.bat                # Windows 一键启动脚本
├── build_exe.bat                    # Windows 单文件 exe 打包脚本
└── requirements-windows.txt         # Windows 可选画面采集依赖
```

---

## 常见问题排查

- **滑动右屏视角不动？**
  1. 先点顶部 **【捕获鼠标】** 让 LarpCity 捕获光标；如误按了 `F10` 释放鼠标，再按一次 `F10` 关闭设置即可。
  2. 可在 **【设置】** 中开启 **【备用右侧 IJKL 镜头摇杆】**，作为纯键盘镜头兜底。
- **按住冲刺（Shift）弹出了中文输入法？**
  - 按配置说明，在游戏窗口把 Windows 输入法切到英文键盘即可。
- **想临时切回 ToDesk 看画面？**
  - 点击顶部 **【画面:开】** 切换为 **【纯控模式】**，此时电脑端采集线程会自动停止，然后在 MatePad 上开启上下分屏（上 ToDesk + 下浏览器）即可。

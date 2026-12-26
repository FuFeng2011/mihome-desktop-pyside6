# 米家桌面版（MI HOME for Desktop）

原生桌面端「米家」复刻：**PySide6/Qt 自绘渲染 + 逐帧动效**，不是网页打包（非 Electron / Tauri / WebView）。
界面与交互按手机端米家设计：首页设备卡片、设备控制页、智能场景与自动化、我的页面。

![tech](https://img.shields.io/badge/UI-Qt%20Custom%20Painting-3478F6) ![lang](https://img.shields.io/badge/python-3.12-3776AB)

---

## 快速开始

### 直接使用（推荐分发方式）
从 GitHub Releases 下载 **`mihome-desktop-1.1.0-portable.exe`**（单文件绿色版，无需安装 Python）或 **`mihome-desktop-1.1.0-setup.exe`**（安装包）。
从源码运行也可以用根目录的 **`启动米家桌面版.bat`**（本质是 `pythonw main.py`，需 PATH 里有 Python）。

> 注：EXE 未做代码签名，首次运行 Windows SmartScreen 可能提示
> 「更多信息 → 仍要运行」，属正常现象。

### 从源码运行（开发）
```bash
pip install -r requirements.txt        # PySide6
python main.py                         # 演示模式：内置模拟设备
python main.py --shots                 # 生成各页面截图到 shots/（视觉验收）
python main.py --debug-login           # 打开登录面板并记录事件流/按钮坐标，供点击测试
```

### 重新打包 EXE
```bash
build_exe.bat                          # 一键打包：图标生成 + PyInstaller 单文件 + 打包内容自检
```
产物是根目录的 `米家桌面版.exe`（内置 Qt 运行时，约 213MB）；`build\` 只放中间文件，`dist\` 已不再使用。
打包配置：`--windowed`（无控制台）、`--onefile`（单文件）、`--distpath "."`（直接落在根目录）、
图标 `assets/app.ico`、版本信息 `assets/version_info.txt`。

打包完会自动跑 `tools/check_bundle_data.py`：读 exe 的归档目录，确认没有把
`state.json` / `cookies.json` / `spec_cache.json` / 头像 / Agent 快照等用户数据，
以及 `tools\` `shots\` `build\` `dist\` 这些开发目录打进去。发现问题会中断构建。

> **换行符**：两个 `.bat` 必须是 **CRLF**。纯 LF 会让 cmd.exe 把 `--onefile`、`goto`
> 截断成乱码并报 `'nefile' is not recognized`。用编辑器保存时请选 CRLF。

### 自检测试
不依赖网络与云端账号，直接读本机缓存的规格/数据：
```bash
python tools\test_coord_resolution.py   # 型号 → siid/piid 坐标解析（需先运行过一次应用）
python tools\test_record_env.py         # 房间温湿度聚合：缺失指标不得当成 0
python tools\test_press_anim.py         # 动画对象销毁后的鼠标事件不崩溃
```
`tools\test_sensor_*.py` 是传感器页的离线/在线排查脚本，依赖真实账号数据。

| 操作 | 效果 |
|---|---|
| 点击设备卡片 / 大卡片 | 进入设备控制页（右侧滑入转场） |
| 点击卡片右上电源键 | 直接开关设备（带动效） |
| 拖动发光滑杆 / 旋钮 | 实时调节亮度、色温、温度、风速… |
| 房间标签 | 滑动胶囊指示器 + 卡片交错出场动画 |
| 场景卡片「执行」 | 全屋设备联动（回家/离家/睡眠/观影…） |
| 底部 Tab | 首页 / 智能 / 我的，交叉淡入切换 |
| 标题栏双击 | 最大化 / 还原；边缘可拖拽缩放窗口 |

### 键盘与鼠标手势

| 快捷键 | 效果 |
|---|---|
| `Esc` | 逐层返回：先关弹层，再退回上一页 |
| 鼠标侧键（返回） | 与 `Esc` 相同 |
| `Ctrl+1 / 2 / 3` | 切换到 首页 / 智能 / 我的 |
| `Ctrl+F` | 打开设备搜索 |
| 搜索框内 `回车` | 直接打开第一台匹配设备 |
| 重命名 / 登录面板内 `回车` | 确认提交 |

---

## 功能清单（复刻手机端）

- **首页**：家庭名称切换、消息中心（未读角标）、添加设备、搜索；
  标签「场景 / 全屋 / 各房间」；环境 chips；场景页的环境曲线（云端 24h 优先、
  本地采样兜底）、安防、按房间的照明卡（全开/全关）；设备网格自适应 2–6 列。
- **设备控制页**：`device_base.device_page_class` 按类型分发——
  - **专用页 12 种**：灯、空调、扫地机、净化器、加湿器、风扇、窗帘、传感器、
    门锁、音箱（演示）、电水壶、摄像机
  - **规格驱动页 `SpecDevicePage`（第 13 个入口）**：插座 / 开关 / 网关 / 路由器 /
    体脂秤 / 香氛机等一律走它；**云端真实音箱**（有 `model`）也走它，
    因为规格页能渲染播放控制、朗读文本、唤醒等全套真实能力
  - 灯：光球亮度/色温/色彩、场景模式、延时关灯（到点真实执行）
  - 空调：温度旋钮、制冷/制热/除湿/送风/自动、风速、摆风/睡眠/节能
  - 扫地机：动态地图 + 轨迹、开始/暂停/回充/局部清扫、扫拖模式、吸力
  - 净化器：PM2.5 圆环 + AQI 配色、模式、风速、滤芯/温湿度
  - 加湿器：水箱波浪、目标湿度、雾量、恒湿/防菌
  - 风扇：扇叶旋转（转速映射风速）、摇头、风类、定时
  - 窗帘：开合动画、比例滑杆、全开/半开/全关、光感联动
  - 传感器：**按官方 miot-spec 决定显示哪些指标**（温湿度计显示温/湿/电量 +
    舒适度 + 曲线；人体存在传感器显示存在状态/光照）——规格里没有的指标一律不显示
  - 门锁、电水壶、摄像机、音箱各含专属交互
  - 每个设备页含：收藏、设备设置（重命名/信息/删除演示设备）
- **智能**：场景卡片（渐变 + 执行 + 详情/删除）、自动化列表（如果…就… + 开关）、
  模板新建、场景新建（图标/配色选择）
- **我的**：渐变个人卡（统计条）、家庭/服务/通用设置分组、隐私与数据、关于页
- **消息中心**、**添加设备**、**环境详情页 / 照明详情页**（`env_light.py`）
- **动效**：按压缩放、点击涟漪、滑杆光晕、数值补间、弹簧插值旋钮、
  卡片交错出场、页面滑入/交叉淡入、Toast 浮层、底部弹窗

---

## 数据链路：如何连接小米服务器拉取实时数据

**UI 与数据层完全解耦**，数据来自两个可切换的来源：

```
┌──────────────── UI（自绘控件 / 动效）────────────────┐
│  HomePage · DevicePages · SpecDevicePage · ProfilePage │
└────────────────────────┬─────────────────────────────┘
                         │  Signal / set_prop()
┌────────────────────────▼─────────────────────────────┐
│                    Store（状态仓库）                    │
│   devices · scenes · automations · messages · save()  │
└───────┬──────────────────────────────────┬───────────┘
        │ 未登录                            │ 登录后
┌───────▼───────────┐            ┌─────────▼─────────────────┐
│ 模拟引擎（默认）   │            │ CloudBridge（小米云适配层） │
│ 传感器漂移/清扫进度 │            │ 15s 轮询 · 控制下发        │
└───────────────────┘            └─────────┬─────────────────┘
                                 ┌─────────▼─────────────────┐
                                 │ MiCloudClient（协议层）    │
                                 └─────────┬─────────────────┘
             ┌─────────────────────────────┼──────────────────────┐
   account.xiaomi.com          api.io.mi.com              miot-spec.org
   （登录/鉴权拿 serviceToken） （设备列表/属性读写/动作）   （型号→siid/piid 规格）
```

### 1. 登录鉴权（`app/cloud/mi_cloud.py`）
三种方式：**扫码登录（推荐，无需密码、天然绕过风控）**、密码登录、应用内浏览器登录。
会话 Cookie 保存在本机 `~/.mihome_desktop/cookies.json`（**密码不落盘、不上传**）。
下次启动自动恢复会话。

### 2. 设备与状态拉取
- `POST /v2/homeroom/gethome` → 家庭与房间（含 roomlist.dids）
- `POST /v2/home/home_device_list` → 设备列表（did / model / name / online）
- `POST /v2/miotspec/prop/get` → 批量读属性（**15 秒**轮询，只把变化写入 Store）
- `POST /v2/miotspec/prop/set` / `/v2/miotspec/action` → 控制下发与动作
- `POST /v2/user/get_user_device_data` → 云端历史曲线（与米家 App 同源）

### 3. 规格映射（`miot-spec.org`）
设备的每个能力是 `(siid, piid)` 坐标。客户端按 `model` 拉取官方 URN 规格并缓存到
`~/.mihome_desktop/spec_cache.json`，再用关键字匹配出坐标。`app/cloud/bridge.py`
的 `PROP_MAP` 就是「内部属性 ↔ miot 属性」映射表，新增属性只需加一行。

匹配要点（`mi_cloud._kw_match` / `find_property`）：
- 以 **URN 段位**为准（`property:on` 的段位就是 `on`），描述文本按**整词**匹配
- 不能退化成子串匹配，否则 `on` 会误配 `Version` / `Region` / `Season Mode`
- 同名属性很常见（每个服务都有自己的 `Switch Status`、指示灯也是 `piid=1`），
  排序必须让「主服务 > 可写 > piid=1」优先

### 4. 接入方式
「我的 → 账号与云端 → 小米账号登录」；登录成功后标题栏变为「已连接小米云」，
首页/设备页自动切换真实数据，控制指令同步下发云端。

### ⚠️ 重要说明（请阅读）
- 小米**没有公开的开放平台 API**，云接口按社区开源实现的非官方协议编写。
  登录可能触发风控/二次验证（报错会给出明确提示）；若协议细节变更，只需调整 `mi_cloud.py`。
- 建议使用**专用小米账号**或先在手机米家 App 正常登录一次再使用。
- 当前控制走云端 RPC；若需要更低延迟，可在此基础上叠加 **miio 局域网直连**
  （同一局域网 + 设备 token，UDP 54321，AES 会话），`send_control()` 是接入点。
- **语义属性**走 `PROP_MAP`；型号规格里没有对应项时控制会写入 `cloud.log`
  而不是静默丢弃，可直接排查。真实读写一律可走规格页的 `"siid.piid"` 通道。
- 未登录时一切功能照常工作（内置模拟设备），方便离线体验界面与动效。

---

## 目录结构

```
米家桌面版/
├── 米家桌面版.exe            # 本地打包产物（不随仓库提交；Releases 上名为 mihome-desktop-1.1.0-portable.exe）
├── 米家桌面版_Setup_1.1.0.exe # 本地安装包（不随仓库提交；Releases 上名为 mihome-desktop-1.1.0-setup.exe）
├── main.py                  # 入口：无边框窗口 / 页面栈转场 / 底部 Tab / 截图与调试模式
├── 启动米家桌面版.bat        # 源码启动（pythonw main.py）
├── build_exe.bat            # 一键打包单文件 EXE（务必保持 CRLF 换行）
├── build_installer.bat      # 一键打安装包（Inno Setup）
├── installer.iss            # 安装包脚本
├── mcp_server.py            # Agent 接入：MCP stdio 服务
├── requirements.txt / README.md / CHANGELOG.md
├── build/                   # PyInstaller 中间产物（可删，会自动重建）
├── assets/                  # app.ico / app_icon.png / version_info.txt
├── tools/
│   ├── make_icon.py         # 图标生成
│   ├── check_bundle_data.py # 打包后自检：包里没有用户数据
│   └── test_*.py            # 回归测试（51 个）
├── app/
│   ├── theme.py             # 配色 / 字体 / 圆角 / 阴影 / 天空渐变
│   ├── anim.py              # 补间 / 弹簧插值 / 帧定时器 / 按压缩放
│   ├── icons.py             # 语义图标封装
│   ├── icons_native.py      # 原生 QPainter 手绘图标库（不依赖字体，打包 100% 可靠）
│   ├── core/
│   │   ├── models.py        # Device / Scene / Automation / Message
│   │   └── store.py         # 状态仓库 + 模拟引擎 + JSON 持久化 + 环境采样
│   ├── cloud/
│   │   ├── mi_cloud.py      # 小米云协议：登录 / 扫码 / 2FA / 属性读写 / 规格 / 历史
│   │   └── bridge.py        # 云桥：同步进 Store、控制下发、型号→类型映射
│   ├── widgets/
│   │   ├── basic.py         # Card / 按钮 / 开关 / NavHeader / Toast / BottomSheet / 滚动
│   │   ├── home_widgets.py  # 手机式大卡 / 深色环境条 / 趋势与环境曲线 / 照明房间卡
│   │   ├── sliders.py       # 发光滑杆 / 色温条 / 圆形旋钮 / 竖向档位条
│   │   ├── tiles.py         # 小卡片 / 大卡片 / 场景卡 / 自动化卡
│   │   ├── misc.py          # 分段器 / 胶囊 / 圆环 / 柱图 / 雷达 / 风扇 / 水波
│   │   ├── qr_login.py      # 扫码登录面板
│   │   └── web_login.py     # 应用内浏览器登录（抓取会话凭证）
│   └── pages/
│       ├── base.py          # 页面基类
│       ├── home.py          # 首页（场景/全屋/房间三态 + 环境曲线）
│       ├── env_light.py     # 环境详情页 + 照明详情页
│       ├── device_base.py   # 设备页骨架 + 页面工厂 device_page_class
│       ├── device_pages.py  # 12 种专用设备控制页
│       ├── spec_device.py   # 规格驱动通用页（按 miot-spec 渲染真实全部能力）
│       ├── automation.py    # 智能（场景 + 自动化）
│       ├── profile.py       # 我的（含云登录入口）
│       ├── messages.py      # 消息中心
│       └── add_device.py    # 添加设备
└── shots/                   # `python main.py --shots` 生成的界面截图
```

## 二次开发

- **加新设备类型**：`models.DeviceKind` 加枚举 + `KIND_INFO` 图标配色 →
  `device_pages.py` 写页面 → `device_base.device_page_class` 注册 →
  `cloud/bridge.PROP_MAP` 加属性映射（不加映射会走规格页，不影响可用性）。
- **加场景动作**：`store.run_scene` 已按 `SceneAction(device_id, prop, value)` 通用执行。
- **主题**：所有颜色/圆角集中在 `theme.py`（`C` 类 + metrics），改一处全局生效。
- **图标**：优先在 `icons_native.py` 里手绘（不依赖字体文件），`icons.py` 的
  `_ICON_MAP` 登记语义名即可全局调用。

## 本机数据

全部位于 `~/.mihome_desktop/`（「我的 → 隐私与数据」可查看大小并一键清除）：

| 文件 | 内容 |
|---|---|
| `cookies.json` | 登录会话凭证（含 serviceToken / ssecurity） |
| `state.json` | 设备 / 场景 / 自动化 / 消息缓存 |
| `spec_cache.json` | 型号 → miot-spec 规格缓存 |
| `cloud.log` | 云端诊断日志（不含密码） |
| `app_error.log` | 未捕获异常（无控制台 EXE 必备） |

## 致谢与声明
界面设计致敬小米「米家」App；本项目为个人学习/桌面端体验实现，与小米公司无隶属关系，
米家商标归其各自所有者。云协议实现参考了社区开源项目的公开文档化流程，
不包含第三方参考代码。

# 修改日志（CHANGELOG）

记录本项目从「能跑」到「可用」过程中的全部修改。每条都写明**根因**，因为同样的坑会再踩第二次。

时间线以文件修改时间为准，按批次倒序。最新在最上面。

---

## 2026-10-27

### 退出登录加二次确认
- `app/pages/profile.py` `_logout()`：不再直接登出，先弹 `BottomSheet`「退出登录？」，说明「退出后会清空本机缓存的设备、房间和环境曲线，重新登录需要再扫一次码」，取消 / 退出登录（红）两个按钮。
- 未登录时仍只 toast，不弹面板。
- 「隐私与数据」里的「清除登录会话（退出登录）」改走同一个确认面板，不再各写一套。
- 新增 `tools/test_logout_confirm.py`（4 项）。

### 开机自启（可选）
- 新增 `app/autostart.py`（约 50 行）：写 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`，不需要管理员权限，也不建快捷方式。
  - `enabled()` / `set_enabled(on)` / `command()`。
  - 注册命令带 `--autostart`：打包版 `"...\米家桌面版.exe" --autostart`；开发态 `pythonw.exe main.py --autostart`（用 pythonw 才不弹黑框）。
- `main.py`：带 `--autostart` 且托盘可用时**只进托盘不弹窗**；托盘不可用则退回显示窗口，否则用户既看不见也唤不出。
- `app/pages/profile.py` 新增「启动」分组 + `_autostart_card()`：`MiSwitch` 绑真实注册表状态，拨动失败（组策略/权限）会把开关拨回原位并提示，界面不骗人。
- 新增 `tools/test_autostart.py`（4 项）。

---

## 2026-10-25

### 「我的」页按手机端米家重做
- `ProfileHeader` 重写：昵称左对齐大字 + 副标题 + 「N 个家庭 · M 台智能设备」胶囊，头像移到右上 76px；删掉统计条与 chevron。
- 新增 `MemberRow`：三个重叠圆头像 + 「+」，头像取云端 `member_list`。
- 新增 `MiCloudClient.get_members(home_id)`：`api_call("/v2/homeroom/member_list", {"home_id": ...})`，合并 `result.list` + `result.userdetail`。

### 副标题不许写假承诺
- 根因：照搬手机端的「管理账号、会员权益等」，但小米会员/改密码要 passport 网页登录态，桌面端根本做不到；点头部也只弹改昵称面板。
- 改：已登录 → `已连接小米云 · N 台在线`；未登录 → `点击头像登录小米账号`。
- 头部点击从「改昵称头像」改为 `_header_clicked()`：已登录 → 账号管理面板；未登录 → 登录面板。账号面板里补「编辑昵称与头像」按钮。

### 设备耗材
- **全品类**：`app/cloud/bridge.py` 新增 `CONSUMABLE_SLUGS`（滤芯 / 主刷 / 滚刷 / 尘袋 / 清洁液 / 滤芯寿命）+ `_consumable_coords(model)` 按 miot 规格扫 slug，`_pull_props` 存成 `consumable:<名称>`。原来只认 `filter-life-level` / `brush-life-level`。
- **电池**：新增 `BATTERY_SLUGS` + `_battery_coord(model)`（带缓存），所有带 `battery-level` / `battery` 属性的设备都会拉电量。原来 `PROP_MAP` 只给 SENSOR / VACUUM / LOCK 登记了电池。
- **界面图标化**（用户要求「不要用文字」）：新增 `_Meter(QWidget)`，每项只画图标 + 进度条，低于 20% 变红。
- 新增 `tools/test_consumables.py`（6 项）。

### 删除桌面端做不到的入口
用户原话：「这些电脑端无法使用的功能（例如链接三方平台）直接删了」。
删掉 6 行纯 toast 摆设：语音控制、家庭网络、连接三方平台、更多设置、商城中心、小米服务。「我的」页只剩**设备耗材**、**全屋智能**两行。

### 中枢与网关（加了又删）
1. 先按「网关 → 子设备」层级列出，用 `parent_id` / `parent_model`（云端真实数据，保留）。
2. 用户指出路由器不是网关 → 改为扫 miot 规格，**只有 `lumi.gateway.v3` 有 `gateway` 服务**；`xiaomi.router.rd08/ra80/rd03` 全都没有。教训：判断设备能力看规格里的 service/property，不能按型号名子串猜。
3. 用户说「直接删了吧」→ 入口行、`_gateways()`、`_is_gateway()`、`_spec_has_gateway()` 全部删除。

---

## 2026-10-24

### 登录：浏览器验证完应用端仍无法登录（核心修复）
**根因**：验证票据一次性且绑定发起会话。用户用**系统浏览器**完成验证，ticket 在浏览器侧被烧掉（页面只剩一个 `ok`）；应用端 `finish_verification()` 用自己独立的 CookieJar + 每次新随机 deviceId 去 `identity/result/check`，永远 `200 loc=None`。→ **「系统浏览器 + 应用端轮询」原理上走不通。**

修复：
- `app/cloud/mi_cloud.py` 新增 `login_by_pass_token()`：用已有 passToken 调 `serviceLogin`，直接换回 `ssecurity` + `location`。
- `app/cloud/bridge.py` `apply_web_session()` 加兜底：ssecurity 为空但有 passToken 时，在后台线程跑换票（同步网络请求约 3 秒，不能卡 UI）。
- `app/pages/profile.py` 两处「打开验证链接」不再拉系统浏览器，改 `open_web_login()` 应用内 WebEngine；按钮文案「在应用内完成验证」。
- `app/widgets/web_login.py` 新增 `login_url` 参数。
- ssecurity 抓取超时后**不再直接放弃**，改为 emit session 走 passToken 兜底（原来放弃 = 兜底永远没机会跑）。
- 轮询 25 次 × 600ms（15 秒）→ 6 次 × 500ms（3 秒）；登录成功自动关面板。

### 删除「云端诊断」
用户原话：「云端验证按钮直接删了算了，没啥用」。它只探 `account.xiaomi.com` 和 `miot-spec.org`，**从不碰真正会失败的 `api.io.mi.com`**。按钮、`_diagnose` 方法、`diagnose_done` 信号、`diagnose_async()`、模块级 `diagnose()` 全部删除。

### ★ 后台同步抢占 Tab
用户原话：「为什么我在 我的 或 自动化 页面等几秒会自动跳会到首页？」
**根因**：`_land_on_home()` 只判断设备详情栈是否为空，没判断当前停在哪个根页；云端每 15 秒轮询 → `sync_done` → 把用户拽回首页。
修：只在「当前是登录引导页」时才切首页，其余情况一律不动。
新增 `tools/test_sync_no_hijack.py`（4 项）。

### 未登录空态
- `bridge.logout()` 补清 `cloud_env` / `env_history` / `device_history`（原来只清 devices/scenes/automations）。
- `home.py` `_build_scene_sections()` 无设备时只画一行提示并 return（原来画出「环境/安防/照明」三个空壳）。
- `main.py` `_on_logout()` 补 `home_page.refresh()`。

### 列数从 4 变 3
**根因**：`_columns()` 读 `self.grid.width()`，而网格宽度是布局结果，`resizeEvent` 时还是上一帧旧值（或 `setMinimumWidth` 的 280），据此算出的列数被 `_last_cols` 锁死。加上滚动条按需出现/消失让可用宽度在 1172/1182 之间跳，正好跨过 4/3 列临界点。
修：抽出唯一算法 `app/widgets/drag_grid.py:grid_cols(viewport_width)`（首页与二级页共用），**无条件预留滚动条宽度**，卡片最小宽 286 → 280。

### 环境图只显示 1 个传感器
**根因**：`/v2/user/get_user_device_data` 的 `key` 参数因型号而异——`lumi.sensor_ht.v1` 用语义名 `temperature`，`xiaomi.sensor_ht.mini` 用 `2.1001`，`miaomiaoce.sensor_ht.t2` 用 `2.1`。只传语义名 → 只有 lumi 有数据。
修：先试语义名，再试规格坐标。顺带把三处请求分块 `20 → 80`（实测 `get_props` 每次固定约 3 秒，与批量大小无关，批量越大越划算；同步耗时 15s → 7s）。

### 云端昵称 / 头像
**死路**（勿重做）：`account.xiaomi.com/pass/userInfo` 无 `X-Requested-With` 头返回 HTML 登录页，带了头返回 `code:302` 要求重新登录；`getUserInfo` / `getProfile` / `open.account.xiaomi.com` / `i.mi.com/api/user/profile` 全 404/401；`api.io.mi.com` 上试了 250+ 路径全 404。
**正确接口**：`api_call("/v2/home/profile", {"id": str(user_id)})` → `{'icon': '...', 'nickname': '挽星河入梦ღ', 'userid': 2383638951}`。`id` 必须是 userId，传 cUserId 返回 `code=-6`。
- `fetch_profile()` 重写；`store` 加 `avatar_url` / `profile_edited`；`bridge._refresh_profile()` + `_cache_avatar()` 下载到 `~/.mihome_desktop/avatar.jpg`。
- 用户在编辑面板改过后不再被云端覆盖。

### 托盘图标在 Win11 折叠区看不到
**排查掉的全部嫌疑**（勿重做）：带窗口、延迟建托盘、`windowIcon()`、多尺寸 QIcon、`FramelessWindowHint`、`WA_TranslucentBackground`、`WM_NCCALCSIZE`、QtWebEngine 导入顺序、完整 TrayIcon + 裸托盘并存——**全部能看到**，只有创建真 `MainWindow` 时看不到。
**真根因**：`build_exe.bat` 的 PyInstaller 命令缺 `--add-data "assets;assets"`。打包后 `_make_icon()` 在 `_MEIPASS` 找不到图标文件 → **空 QIcon** → Qt 打印 `QSystemTrayIcon::setVisible: No Icon set` → **不调 `Shell_NotifyIcon`**，图标从未注册。
修：`build_exe.bat` + `米家桌面版.spec` 补 assets；`_make_icon()` 加兜底（assets 缺失时用 `icons.pixmap()` 画），保证 QIcon 永不为空。
附带：`app/tray.py` 新增 `TaskbarWatchdog`，监听 `TaskbarCreated` 广播后自动重挂图标。

### 托盘右键菜单
- 「显示主界面 → 分隔 → 各房间（二级菜单）→ 分隔 → 立即同步 → 分隔 → 设置 → 分隔 → 退出」。
- 房间二级菜单：`查看{房间}` + 可交互设备（灯/空调/风扇/开关等），`setCheckable` + 开/关颜色区分，离线设备禁用并标注「（离线）」；传感器/门锁不列。
- 菜单每次展开重填（房间随云端同步变化），弹窗 130ms 淡入。

---

## 2026-10-23

### 动画全面重做
用户原话：「动画做的太烂了」，选择「全都要，按优先级从最烂的开始」。

**页面切换的两个真根因**：
1. **重影**：`home.py` / `automation.py` / `profile.py` 三个根页的 `paintEvent` 都是 `pass`（透明，靠窗口画天空渐变）。只要两张根页同时可见就必然透出下层。→ 整页 opacity 淡入方案彻底行不通（试过，能看见底下首页的「登录小米账号」按钮）。
2. **首帧空白/错位**：`_slide` 用 `base_x = widget.x()` 相对位移，但页面初始 x=0，tween 第一个值到达前页面停在最终位置再跳过去。

修：
- `switch_root`：旧页立刻 hide，新页从侧边滑入，全程不透明。
- `push` / `pop`：下层页面不隐藏（当背景），加 3% 视差。
- `_slide` / `_parallax` 改用**绝对坐标**，调用方先 `move` 到起点；`QEasingCurve.OutQuint`。
- `_fade()` 整个删除。

**动画底座 `app/anim.py`**：
- 新增 `SPEED = 0.72`，`tween()` 里统一乘——所有调用点时长缩 28%，改手感只改这一个数。
- `SpringValue` 从「纯指数逼近」（名字叫弹簧但没速度项、没过冲）重写为**真弹簧**：按 `FrameTimer` 的 dt 积分，`accel = k*diff - c*vel`，阻尼比 0.65 → 约 7% 过冲，帧率无关。
- `appear()` 重写：透明度与位移共用一条曲线（原来两条独立动画会错拍）；先同步建 effect 置 0（原来在 `singleShot` 里才建，delay 期间先闪一帧完整内容）；只有非布局管理的控件才做位移。
- 图表慢动画 520/620/700ms → 380/460/480ms。
- `FanBlades` / `WaveTank` / `VacuumMap` 补 `showEvent` 重订阅帧定时器（原来只有 `hideEvent` 退订，隐藏后再显示就永久静止）。
- 设备页新增 `on_enter()`：卡片逐条淡入（导航栏不参与，它跟页面一起滑进来，再淡一次会先空一帧）。

**事故**：用 `pwsh` 的 `(Get-Content -Raw) -replace ... | Set-Content` 批量改 `app/widgets/misc.py` 把 UTF-8 写坏了（PowerShell 以 GBK 读入，15 处中文变 U+FFFD）。项目不是 git 仓库，无版本可回滚。
→ **教训：绝不用 pwsh 管道改含中文的源码，只用 write/edit 工具。**

---

## 2026-10-22

### 打包
- 两个 `.bat` 原本是纯 LF，cmd.exe 会把 `--onefile`、`goto` 截断成乱码（报 `'nefile' is not recognized`）→ 改回 CRLF。
- `build_exe.bat` 补 `--add-data "assets;assets"`（见上「托盘图标」）。
- 打包前必须先 `Get-Process -Name '米家桌面版' | Stop-Process -Force`，否则 `PermissionError: [WinError 5] 拒绝访问 dist\米家桌面版.exe`。

### README 重写
按实际代码核对后重写，修正 6 处过时信息（目录树缺 6 个模块、测试清单、设备页数量等）。

---

## 更早（2026-10-17 及之前）

### 三个真 bug
1. `app/core/store.py` `record_env()` 把缺失的指标当成 0（`float(t or 0)`），导致单指标房间的湿度被算成 0 → 改为缺失即 `None`。
2. `app/cloud/mi_cloud.py` `_kw_match` 用子串匹配，`台灯` 会误配到 `台灯pro` → 改为分词 + 精确优先。
3. `app/cloud/bridge.py` `send_control` 没校验设备是否可电源控制 → 传感器也会收到 `on` 命令。

### 代理导致的云连接失败
**根因**：用户机器的系统代理 `http://127.0.0.1:12334` 对 `api.io.mi.com` 直接 RST，表现为 `SSLEOFError`。
修：`app/cloud/mi_cloud.py` 的 opener 显式装 `urlrequest.ProxyHandler({})` 绕过代理（小米云必须直连）。

### 环境条「亮灯 0 / 加湿关闭」
用户要求：「有亮灯就显示，没有就不显示，别搞个 0；环境同理（不是只有加湿器，空调、风扇都算）」。
→ 环境条改为「有值才显示」，统计范围覆盖所有能制冷的品类，不再写死加湿器。

### 设备离线却显示运行中
**根因**：`_stats` 只判断 `powered` 不判断 `online`，设备断开前的陈旧 `power=True` 被算成运行中。
→ 同时判断两者。

### 其他
- 4 列布局：删掉卡片之间的 `addStretch(1)`（它把间距撑到 156px，看起来「太空」），改均分。
- 灯页：删掉底部重复的信息条（「已开启」+「6500K · 亮度 100%」跟上面大号亮度完全重复）；主卡改用当前灯色做背景，去掉那个黑色光球。
- 传感器：只有真有 `temperature` / `humidity` 属性的设备才漂移模拟值，门窗/人体传感器不再凭空出现 `23.9° 48%`。
- 图标：全部改为 `app/icons_native.py` 里按设备名手绘（小米没有按型号返回设备图标的公开接口，试过 4 类证据全部否定）。

---

## 开发约定（踩过坑才有的）

1. **禁止用 pwsh 管道改含中文的 `.py`**——会把 UTF-8 写坏成乱码，项目没有 git 可回滚。只用 `write` / `edit`。
2. **打包前先杀进程**，否则 EXE 被占用写不进去。
3. **离屏自检必须带 `QT_QPA_PLATFORM=offscreen`**——`mi_cloud.py` 据此把数据目录改道到 `%TEMP%\mihome_desktop_offscreen`，不污染真实账号数据。
4. **判断设备能力看 miot 规格里的 service/property**，不要按型号名子串猜。
5. **整页不能用 opacity 淡入做转场**——根页是透明的，只要 opacity < 1 就必然重影。用位移。
6. **`python -m py_compile` 发现不了 `PySide6.QtGui.QRect` 这类导入错误**（运行时才抛）；被宽泛 `except` 吞掉后表现为「功能完全不生效」。
7. 自检脚本里的假 Store，`devices_by_room` 每次返回新对象会让 `_toggle` 拿不到同一实例——用类属性共享列表。

---

## 自检脚本清单（`tools/`，共 28 个）

全部离线可跑，不依赖网络与账号：

| 脚本 | 覆盖 |
|---|---|
| `test_anim.py` | 速度系数 / 弹簧收敛 / 过冲 / 帧率无关 / 换目标 |
| `test_autostart.py` | 注册表往返 / 关闭幂等 / 界面开关一致 / `--autostart` |
| `test_button_colors.py` | 按钮配色（`QColor` 解析不了 `rgba()` 字符串，会画成纯黑） |
| `test_can_power.py` | 可电源控制的品类集合 |
| `test_climate_props.py` | 温湿度属性坐标解析 |
| `test_columns.py` | 各分辨率下的列数单调一致 |
| `test_consumables.py` | 耗材 / 电池聚合 |
| `test_coord_resolution.py` | 型号 → siid/piid 坐标解析 |
| `test_drag_order.py` | 卡片拖动排序 |
| `test_home_chips.py` | 环境条 + 分组路由 |
| `test_icons.py` | 语义图标名全部可解析 |
| `test_light_color.py` | 色温 → RGB |
| `test_logged_out_empty.py` | 未登录空态 + 假承诺反向断言 |
| `test_login_fallback.py` | 登录兜底链路 |
| `test_logout_confirm.py` | 退出确认 |
| `test_press_anim.py` | 动画对象销毁后鼠标事件不崩 |
| `test_profile_smoke.py` | 「我的」页冒烟 |
| `test_profile_throttle.py` | 「我的」页刷新节流（刷新风暴会卡顿） |
| `test_qr_login_url.py` | 扫码登录 URL |
| `test_record_env.py` | 房间温湿度聚合：缺失指标不得当成 0 |
| `test_scenes.py` | 云端场景解析 |
| `test_sensor_off.py` / `test_sensor_online.py` | 传感器页离线/在线排查 |
| `test_sensor_readings.py` | 传感器读数不造假 |
| `test_spec_page.py` | 规格驱动页渲染 |
| `test_sync_no_hijack.py` | 后台同步不抢 Tab |
| `test_tray.py` | 托盘菜单布局 + 设备开关 |
| `test_window_hit.py` | 无边框窗口边缘命中 |

回归跑法：
```powershell
$env:QT_QPA_PLATFORM='offscreen'
Get-ChildItem tools\test_*.py | ForEach-Object { python $_.FullName }
```

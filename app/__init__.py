# -*- coding: utf-8 -*-
"""米家桌面版 · 包根

版本号只在这里定义一次。其余位置（diagnostics / agent_api / MCP server /
「我的」页 / 安装包 / exe 版本资源）全部从这里读，或由 tools/bump_version.py
在升版本时同步写入。

为什么集中到一处：版本号原先散在七个文件里，每次发版都要手改一遍，
漏掉一个就会出现「关于页写着 1.1.0、安装包却叫 1.0.0」这种自相矛盾的状态，
用户没法判断自己装的到底是哪一版。

版本规则（用户 2026-12-13 定）：

- 大更新（新增功能、行为改变）→ MINOR +1，PATCH 归零：1.0.0 → 1.1.0
- 小更新（修 bug、调文案）    → PATCH +1，MINOR 不动：1.1.0 → 1.1.1

升版本用 `python tools\\bump_version.py --minor` / `--patch`，它会同步
assets/version_info.txt 与 installer.iss，不要手改别处。
"""

__version__ = "1.1.0"

VERSION = __version__

__all__ = ["__version__", "VERSION"]

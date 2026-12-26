# -*- coding: utf-8 -*-
"""MCP 配置里 `command` 必须是能验明的绝对路径。

用户提醒过的坑：只写 `python`，靠客户端继承的 PATH 去找。客户端从开始菜单
启动时 PATH 往往没有解释器，WindowsApps 里那个 python.exe 又是商店转发桩，
两种情况都表现为「MCP 连不上、但没有任何报错」。
"""
import io
import json
import os
import sys
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import agent_api as A  # noqa: E402

failures = []


def check(name, ok, detail=""):
    if ok:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}  {detail}")
        failures.append(name)


print("1) 源码运行时")
py = A.python_exe()
check("返回的是字符串", isinstance(py, str) and bool(py), repr(py))
check("是绝对路径且文件存在", Path(py).is_file() and Path(py).is_absolute(), py)
check("就是当前解释器", Path(py).resolve() == Path(sys.executable).resolve(), py)
check("不是裸 python", Path(py).name.lower().startswith("python"), py)

print("2) 打包运行时（模拟 sys.frozen）")
_saved = getattr(sys, "frozen", None)
had = hasattr(sys, "frozen")
try:
    sys.frozen = True
    packed = A.python_exe()
finally:
    if had:
        sys.frozen = _saved
    else:
        del sys.frozen
check("打包版不会把 exe 当解释器", Path(packed).name.lower().startswith("python"),
      packed)
check("打包版给出的是存在的文件或裸名字",
      Path(packed).is_file() or packed in ("python", "python3"), packed)
if Path(packed).is_file():
    check("打包版优先避开商店转发桩", "windowsapps" not in packed.lower(), packed)

print("3) cmd 行构造")
script = str(ROOT / "mcp_server.py")
line = A.mcp_command_line(script)
check("有 command 与 args", set(line) == {"command", "args"}, str(line))
check("command 与本函数一致", line["command"] == A.python_exe(), str(line))
check("args 指向 mcp_server.py", line["args"] == [script], str(line["args"]))
cfg = json.dumps({"mcpServers": {"mihome": line}}, ensure_ascii=False, indent=2)
check("片段能序列化且可回读", json.loads(cfg)["mcpServers"]["mihome"]["command"]
      == line["command"])

print("4) 防回归：profile 页不许再写死裸 python")
src = io.open(ROOT / "app" / "pages" / "profile.py", encoding="utf-8").read()
check('没有 "command": "python" 字面量', '"command": "python"' not in src
      and '"command":"python"' not in src)
check("用的是 python_exe()", "python_exe()" in src)
check("面板里会显示解释器那一行", '("解释器"' in src)
check("agent_api 里实现了 python_exe", "def python_exe" in
      io.open(ROOT / "app" / "agent_api.py", encoding="utf-8").read())

print("5) 客户端实际能起得来")
import subprocess  # noqa: E402
proc = subprocess.run([line["command"], line["args"][0], "--selftest"],
                      capture_output=True, timeout=60)
out = (proc.stdout or b"").decode("utf-8", "replace")
check("解释器能执行 mcp_server.py", proc.returncode == 0,
      f"rc={proc.returncode} out={out[:160]}")
check("selftest 自报就绪", "SELFTEST OK" in out, out[:200])

if failures:
    print(f"\n{len(failures)} 项失败：" + "、".join(failures))
    sys.exit(1)
print("\n全部通过：command 是绝对路径；打包版不会误填 exe；能真正拉起 MCP server")

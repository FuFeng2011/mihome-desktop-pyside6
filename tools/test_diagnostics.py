# -*- coding: utf-8 -*-
"""问题反馈文件（app/diagnostics.py）的回归测试。

要点只有两个：内容够排查用，凭据一个字都不能流出去。
"""
import io
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import diagnostics as D  # noqa: E402

failures = []


def check(name, ok, detail=""):
    if ok:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}  {detail}")
        failures.append(name)


TOKEN = "Svc" + "x" * 213                    # 216 字符
SSECURITY = "kpNf1DMbgp09nPnE0ziKQw=="
LEAKY = "deadbeefcafe1234567890"


def make_data_dir():
    root = Path(tempfile.mkdtemp(prefix="mihome_diag_"))
    state = {
        "home_name": "我的家",
        "nickname": "测试",
        "device_order": {},
        "room_order": {"主卧": 0, "诊所": 1},
        "devices": [
            {"id": "d1", "name": "开大门", "room": "诊所", "kind": "plug",
             "online": True, "props": {"did": "1086131806.s2", "model": "giot.switch.v64ksm"}},
            {"id": "d2", "name": "廊灯", "room": "主卧", "kind": "plug",
             "online": False, "props": {"did": "2081611148.s5", "model": "dlx.switch.md04k",
                                        "split_dids": ["a.b"]}},
        ],
        "scenes": [{"id": "s1"}, {"id": "s2"}],
        "automations": [{"id": "a1"}],
    }
    io.open(root / "state.json", "w", encoding="utf-8").write(
        json.dumps(state, ensure_ascii=False))
    cookies = {"serviceToken": TOKEN, "ssecurity": SSECURITY,
               "userId": "2383638951", "passToken": "P" * 40}
    io.open(root / "cookies.json", "w", encoding="utf-8").write(
        json.dumps(cookies, ensure_ascii=False))
    io.open(root / "cloud.log", "w", encoding="utf-8").write(
        "[2026-11-17 23:11:05] app start, frozen=True\n"
        "[2026-11-17 23:11:05] restore session: token=ok ssecurity=ok\n"
        f"[2026-11-17 23:11:09] request token={LEAKY} ssecurity={SSECURITY}\n"
        "[2026-11-17 23:11:12] sync ok: 2 devices\n")
    io.open(root / "app_error.log", "w", encoding="utf-8").write(
        "[2026-11-12 00:44:11] THREAD\nRuntimeError: Signal source has been deleted\n")
    io.open(root / "spec_cache.json", "w", encoding="utf-8").write(
        json.dumps({"giot.switch.v64ksm": {}, "dlx.switch.md04k": {}}))
    return root


root = make_data_dir()
os.environ["MIHOME_DATA_DIR"] = str(root)

print("1) 数据目录规则")
check("data_dir 跟随 MIHOME_DATA_DIR", D.data_dir() == root, str(D.data_dir()))

print("2) 脱敏")
check("长值被遮成长度", D._mask("abcdef123456") == "***(长 12)", D._mask("abcdef123456"))
red = D._redact(f'request token={LEAKY} ssecurity="{SSECURITY}"')
check("token 原值不残留", LEAKY not in red, red)
check("ssecurity 原值不残留", SSECURITY not in red, red)
check("保留长度提示", "长 %d" % len(LEAKY) in red, red)
check("token=ok 不被破坏", D._redact("restore session: token=ok ssecurity=ok")
      == "restore session: token=ok ssecurity=ok",
      D._redact("restore session: token=ok ssecurity=ok"))

print("3) 报告内容")
text = D.build_report(generated_at="2026-11-17 23:50:00")
for must in ("米家桌面版 · 问题反馈", "运行环境", "登录状态", "设备清单（共 2 台）",
             "开大门", "廊灯", "诊所", "主卧", "cloud.log 最后 200 行",
             "app_error.log 最后 120 行", "规格缓存型号    2",
             "手动场景        2", "自动化          1", "已去掉 token"):
    check(f"包含「{must}」", must in text, text[:200])
check("设备明细带 did", "did=1086131806.s2" in text)
check("离线状态被标出", "廊灯" in text and "离线" in text)
check("分身数量被标出", "分身 1" in text)

print("4) 报告里不含任何凭据原值")
check("serviceToken 不泄漏", TOKEN not in text)
check("ssecurity 不泄漏", SSECURITY not in text)
check("passToken 不泄漏", ("P" * 40) not in text)
check("日志里的 token 不泄漏", LEAKY not in text)

print("5) 落盘")
out_dir = Path(tempfile.mkdtemp(prefix="mihome_diag_out_"))
path = D.write_report(dest=out_dir)
check("文件存在", path.exists(), str(path))
check("文件名合规", path.name.startswith(f"{D.APP_NAME}-问题反馈-")
      and path.suffix == ".txt", path.name)
body = io.open(path, encoding="utf-8").read()
check("内容非空且是完整报告", "设备清单（共 2 台）" in body and len(body) > 500, str(len(body)))
check("落盘文件也不含凭据", TOKEN not in body and SSECURITY not in body)
check("时间戳符合 YYYYMMDD-HHMMSS", len(path.stem.split("-")[-2]) == 8
      and len(path.stem.split("-")[-1]) == 6, path.stem)

print("6) 内存 Store 优先于 state.json")
class _Dev:
    def __init__(self, name):
        self.name = name
        self.room = "客厅"
        self.kind = "light"
        self.online = True
        self.props = {"did": "memory.1", "model": "yeelink.light.lamp1"}

class _Store:
    devices = {"m1": _Dev("内存里的台灯")}

mem = D.build_report(store=_Store(), generated_at="2026-11-17 23:50:00")
check("用内存设备", "内存里的台灯" in mem and "开大门" not in mem)

shutil.rmtree(root, ignore_errors=True)
shutil.rmtree(out_dir, ignore_errors=True)

if failures:
    print(f"\n{len(failures)} 项失败：" + "、".join(failures))
    sys.exit(1)
print("\n全部通过：反馈文件内容齐全、凭据零泄漏、落盘文件名合规")

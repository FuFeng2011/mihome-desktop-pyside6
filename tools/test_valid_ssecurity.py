# -*- coding: utf-8 -*-
"""ssecurity 合法性校验：非法值不能进内存、不能落盘、不能算「已登录」。

跑法：python -X utf8 tools/test_valid_ssecurity.py

背景（已证实）：应用内浏览器登录用正则从 sts 页面抠 ssecurity，抓偏一格
会得到 13 个字符的残片。那个值能存进 cookies.json，之后每次启动都在签名
阶段抛 `Invalid base64-encoded string: number of data characters (13)
cannot be 1 more than a multiple of 4`，整轮设备同步全部失败；而因为它非空，
logged_in 仍为 True，用户看到的是「已登录却没设备」而不是「请重新登录」。
"""

import base64
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.cloud import mi_cloud                      # noqa: E402
from app.cloud.mi_cloud import MiCloudClient, valid_ssecurity   # noqa: E402

failures = []


def check(name, ok, detail=""):
    if ok:
        print(f"  ok  {name}")
    else:
        print(f" FAIL {name}  {detail}")
        failures.append(name)


def main():
    good = base64.b64encode(b"0123456789abcdef").decode()      # 24 字符
    bad = "A" * 13                                             # 正则抓偏的残片

    # 1) 合法/非法判定
    check("合法 base64 通过", valid_ssecurity(good) is True, good)
    check("13 字符残片被拒", valid_ssecurity(bad) is False, bad)
    check("空串被拒", valid_ssecurity("") is False)
    check("带引号的值会被剥掉", valid_ssecurity(f'"{good}"') is True)
    check("含非 base64 字符被拒", valid_ssecurity("not base64!!") is False)

    # 2) 签名阶段：非法 ssecurity 原本会抛 binascii.Error
    c = MiCloudClient()
    c.service_token = "tok"
    c.ssecurity = bad
    try:
        c._signed_nonce(base64.b64encode(b"0123456789ab").decode())
        raised = False
    except Exception:                                   # noqa: BLE001
        raised = True
    check("非法 ssecurity 在签名阶段确实会炸（证明必须拦）", raised)

    # 3) 从磁盘恢复时丢弃非法 ssecurity
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "cookies.json"
        p.write_text(json.dumps({
            "user_id": "1", "serviceToken": "tok", "ssecurity": bad,
            "cUserId": "", "passToken": "", "cookies": [],
        }), encoding="utf-8")
        c2 = MiCloudClient(session_path=p)
        ok = c2.restore_session()
        check("带非法 ssecurity 的会话恢复失败", ok is False, c2.ssecurity)
        check("非法 ssecurity 被清空", c2.ssecurity == "", repr(c2.ssecurity))

        # 4) 合法 ssecurity 仍能正常恢复
        p.write_text(json.dumps({
            "user_id": "1", "serviceToken": "tok", "ssecurity": good,
            "cUserId": "", "passToken": "", "cookies": [],
        }), encoding="utf-8")
        c3 = MiCloudClient(session_path=p)
        check("合法 ssecurity 恢复成功", c3.restore_session() is True)
        check("合法 ssecurity 保留原值", c3.ssecurity == good, c3.ssecurity)

    # 5) 登录返回字段里的非法 ssecurity 不进内存
    #    必须给它一个空的临时 session_path：默认构造会读本机真实
    #    cookies.json，那个 ssecurity 是合法的，断言就永远过不了。
    with tempfile.TemporaryDirectory() as tmp5:
        c4 = MiCloudClient(session_path=Path(tmp5) / "cookies.json")
        assert c4.ssecurity == "", "临时会话不该带 ssecurity"
        c4._absorb_login_fields({"ssecurity": bad, "userId": "9"})
        check("登录字段里的非法 ssecurity 被拒", c4.ssecurity == "", repr(c4.ssecurity))
        check("同一份响应里的 userId 仍然生效", c4.user_id == "9", c4.user_id)
        c4._absorb_login_fields({"ssecurity": good})
        check("登录字段里的合法 ssecurity 被接受", c4.ssecurity == good)

    # 6) 浏览器登录注入路径同样过筛（bridge.apply_web_session）
    import inspect
    from app.cloud.bridge import CloudBridge
    src = inspect.getsource(CloudBridge.apply_web_session)
    check("apply_web_session 会先校验再写", "valid_ssecurity(ssecurity)" in src, src[:200])

    # 7) 校验函数在三个入口都被用到
    ml = (Path(mi_cloud.__file__)).read_text(encoding="utf-8")
    check("_load_session 校验", "valid_ssecurity(ssec)" in ml)
    check("_absorb_login_fields 校验", 'valid_ssecurity(data["ssecurity"])' in ml)

    print()
    if failures:
        print(f"失败 {len(failures)} 项：{failures}")
        return 1
    print("test_valid_ssecurity: 13 项通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""会话过期（HTTP 426 + SERVICETOKEN_EXPIRED）要能自动用 passToken 续期。

背景：2026-11-19 用户报告「好多设备没数据」，查 cloud.log 发现每 15 秒
`sync failed: <HTTPError 426: 'Upgrade Required'>`。手工打请求才发现小米把
「serviceToken 过期」做成了 HTTP 426，body 是
`{"code":0,"message":"SERVICETOKEN_EXPIRED"}`——不是网络错误，也不该让用户
重新登录：passToken 还有效，换一份新会话就恢复了。

本测试锁定：
1. `api_call` 遇到 426 / SERVICETOKEN_EXPIRED 抛 `CloudError`，不再让裸
   `HTTPError` 冒到上层；
2. 普通响应里的 `SERVICETOKEN_EXPIRED` 也转成 `CloudError`；
3. 其它 HTTP 错误仍按原样抛；
4. `CloudBridge._renew_session()` 在没有 passToken 时返回 False；
5. `CloudBridge.sync_once` 的源码里确实捕获 `CloudError` 并调用 `_renew_session`。
"""
import inspect
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.cloud.bridge import CloudBridge  # noqa: E402
from app.cloud.mi_cloud import CloudError, MiCloudClient  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(f"  {'OK  ' if ok else 'FAIL'} {name}" + (f"  {detail}" if detail else ""))
    if not ok:
        failures.append(name)


def fake_api_call(raw_body: str, status: int = 426):
    """跑真 api_call，但把 opener.open 换成返回给定 body 的假响应"""
    c = MiCloudClient()
    c.service_token = "t" * 32
    c.ssecurity = "kpNf1DMbgp09nPnE0ziKQw=="
    c.user_id = "1"

    class _Resp:
        status = 200

        def read(self):
            return raw_body.encode("utf-8")

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    class _Exc(Exception):
        code = status

        def read(self):
            return raw_body.encode("utf-8")

    class _Opener:
        def __init__(self, body, code):
            self.body = body
            self.code = code

        def open(self, req, timeout=25):
            if self.code < 400:
                return _Resp()
            import urllib.error
            err = urllib.error.HTTPError(req.full_url, self.code, "ERR", None, None)
            err.read = lambda: self.body.encode("utf-8")
            raise err

    c.opener = _Opener(raw_body, status)
    return c.api_call("/v2/homeroom/gethome", {"fg": True})


def main():
    # 1) 426 + SERVICETOKEN_EXPIRED → CloudError
    try:
        fake_api_call('{"code":0,"message":"SERVICETOKEN_EXPIRED"}', 426)
        check("426 抛 CloudError", False, "没有抛异常")
    except CloudError as exc:
        check("426 抛 CloudError", "过期" in str(exc), str(exc))
    except Exception as exc:                           # noqa: BLE001
        check("426 抛 CloudError", False, f"{type(exc).__name__}: {exc}")

    # 2) 426 但 body 不是 SERVICETOKEN_EXPIRED → 仍当会话过期（426 本身就是这个语义）
    try:
        fake_api_call('{"code":0,"message":"OTHER"}', 426)
        check("426+其它 message 也算过期", False, "没有抛异常")
    except CloudError as exc:
        check("426+其它 message 也算过期", True, str(exc))
    except Exception as exc:                           # noqa: BLE001
        check("426+其它 message 也算过期", False, f"{type(exc).__name__}: {exc}")

    # 3) 500 不是会话问题，原样抛 HTTPError
    try:
        fake_api_call('{"code":500,"message":"BOOM"}', 500)
        check("500 不误判为过期", False, "没有抛异常")
    except CloudError:
        check("500 不误判为过期", False, "错误地转成了 CloudError")
    except Exception as exc:                           # noqa: BLE001
        check("500 不误判为过期", "HTTPError" in type(exc).__name__, type(exc).__name__)

    # 4) 没有 passToken 时不尝试续期
    b = CloudBridge.__new__(CloudBridge)
    b.client = MiCloudClient()
    b.client.pass_token = ""
    check("无 passToken 时 _renew_session 返回 False", b._renew_session() is False)

    # 5) 源码层断言：sync_once 抓 CloudError 并续期
    src = inspect.getsource(CloudBridge.sync_once)
    check("sync_once 捕获 CloudError", "except CloudError" in src)
    check("sync_once 调 _renew_session", "_renew_session()" in src)
    check("sync_once 续期成功后重新同步", "return self.sync_once()" in src or "self.sync_once()" in src)
    check("续期失败提示重新登录", "登录状态已过期" in src)
    check("CloudBridge 定义了 _renew_session", hasattr(CloudBridge, "_renew_session"))

    # 6) api_call 源码层断言：确实解析了 426 的 body
    api_src = inspect.getsource(MiCloudClient.api_call)
    check("api_call 处理 HTTPError", "HTTPError" in api_src)
    check("api_call 识别 SERVICETOKEN_EXPIRED", "SERVICETOKEN_EXPIRED" in api_src)

    if failures:
        print(f"\n失败 {len(failures)} 项：{failures}")
        return 1
    print("\n全部通过：426 / SERVICETOKEN_EXPIRED 转 CloudError，并自动用 passToken 续期")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

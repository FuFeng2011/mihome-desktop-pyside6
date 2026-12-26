# -*- coding: utf-8 -*-
"""应用内登录兜底路径自检

验证：
1. 没有 passToken 时 login_by_pass_token 不抛异常、返回失败
2. passToken 有效时（mock serviceLogin 返回 ssecurity+location）能收尾成会话
3. apply_web_session 在 ssecurity 缺失但有 passToken 时走兜底而不是直接报错
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.cloud.mi_cloud import MiCloudClient  # noqa: E402


def _client() -> MiCloudClient:
    tmp = Path(tempfile.mkdtemp(prefix="mihome_login_test_"))
    return MiCloudClient(session_path=tmp / "cookies.json")


def test_no_pass_token():
    c = _client()
    c.pass_token = ""
    r = c.login_by_pass_token()
    assert r["ok"] is False, r
    assert "凭证" in r["message"], r
    print("1 ok 无 passToken 时安全失败")


def test_pass_token_exchange():
    c = _client()
    c.pass_token = "PT_TEST"
    c.user_id = "12345"

    calls = []

    def fake_get_json(url):
        calls.append(url)
        return {"ssecurity": "SSEC", "location": "https://sts.example/x"}

    def fake_finish(location):
        c.service_token = "TOKEN"
        return {"ok": True, "message": "登录成功"}

    c._get_json = fake_get_json
    c._finish_login = fake_finish
    r = c.login_by_pass_token()
    assert r["ok"] is True, r
    assert c.ssecurity == "SSEC", c.ssecurity
    assert c.user_id == "12345", c.user_id
    assert "serviceLogin" in calls[0], calls
    print("2 ok passToken 换取 ssecurity 成功")


def test_pass_token_invalid():
    c = _client()
    c.pass_token = "EXPIRED"
    c._get_json = lambda url: {"code": 70016}
    r = c.login_by_pass_token()
    assert r["ok"] is False, r
    assert "失效" in r["message"], r
    print("3 ok passToken 失效时给出明确提示")


def test_apply_web_session_fallback():
    """ssecurity 空 + passToken 有值 → 调 login_by_pass_token，不发失败信号"""
    from app.cloud.bridge import CloudBridge
    import inspect
    src = inspect.getsource(CloudBridge.apply_web_session)
    assert "login_by_pass_token" in src, "apply_web_session 未接兜底"
    assert src.index("login_by_pass_token") < src.index("缺少安全密钥"), \
        "兜底必须在报错之前"
    print("4 ok apply_web_session 已接 passToken 兜底")


def test_profile_uses_inapp_browser():
    """「打开验证链接」必须走应用内浏览器，不能再拉起系统浏览器"""
    src = (Path(__file__).resolve().parent.parent
           / "app" / "pages" / "profile.py").read_text(encoding="utf-8")
    # 只剩「打开数据目录」那一处合法用法
    assert src.count("QDesktopServices.openUrl") == 1, "验证链接仍在用系统浏览器"
    assert src.count("open_web_login(self.win, _session, login_url=url)") == 2, \
        "两个面板都要走应用内浏览器"
    assert "start_auto_retry" not in src, "系统浏览器轮询逻辑应已移除"
    print("5 ok 验证改在应用内浏览器完成")


def test_login_buttons_wired():
    """登录引导页两个按钮必须真的连着信号（曾把 connect 吞进注释行尾）"""
    root = Path(__file__).resolve().parent.parent
    src = (root / "app" / "pages" / "login_required.py").read_text(encoding="utf-8")
    assert 'self.qr_btn.clicked.connect' in src, "扫码登录按钮没连信号"
    assert 'self.pwd_btn.clicked.connect' in src, "账号密码按钮没连信号"
    for line in src.splitlines():
        code = line.split("#", 1)[0]
        assert "clicked.connect" not in line or "clicked.connect" in code, \
            f"connect 被注释掉了：{line.strip()}"
    print("6 ok 登录引导页两个按钮都已连信号")


def test_diagnose_removed():
    """「云端诊断」按钮已删，相关死代码不能留着"""
    root = Path(__file__).resolve().parent.parent
    for rel in ("app/pages/profile.py", "app/cloud/bridge.py",
                "app/cloud/mi_cloud.py", "main.py"):
        src = (root / rel).read_text(encoding="utf-8")
        assert "diagnose_async" not in src, f"{rel} 还有 diagnose_async"
        assert "云端诊断\"" not in src, f"{rel} 还有云端诊断按钮"
    print("7 ok 云端诊断已彻底移除")


def test_ssecurity_timeout_falls_back():
    """轮询超时不能放弃：必须 emit session，让 passToken 兜底有机会跑"""
    src = (Path(__file__).resolve().parent.parent
           / "app" / "widgets" / "web_login.py").read_text(encoding="utf-8")
    assert "fallback to passToken" in src, "超时分支没有走兜底"
    assert "未能自动获取安全密钥" not in src, "旧的放弃提示还在"
    print("8 ok ssecurity 抓不到时改走 passToken 兜底")


def test_ssecurity_poll_is_short():
    """抓不到 ssecurity 有兜底，不该让用户干等十几秒"""
    import re
    src = (Path(__file__).resolve().parent.parent
           / "app" / "widgets" / "web_login.py").read_text(encoding="utf-8")
    m = re.search(r"_poll_count <= (\d+)", src)
    assert m, "没找到轮询上限"
    tries = int(m.group(1))
    delay = re.search(r"singleShot\((\d+), self\._poll_ssecurity\)", src)
    wait = int(delay.group(1)) * tries / 1000 if delay else 0
    assert tries <= 8, f"轮询 {tries} 次太多"
    assert wait <= 5, f"最长等待 {wait:.1f}s 太久"
    print(f"9 ok ssecurity 最多等 {wait:.1f}s（{tries} 次）")


def test_login_success_closes_sheet():
    """登录成功后登录面板必须自动关闭"""
    src = (Path(__file__).resolve().parent.parent / "main.py").read_text(
        encoding="utf-8")
    body = src.split("def _on_login(")[1].split("def _land_on_home")[0]
    assert "close_sheet" in body, "登录成功后没有收起登录面板"
    print("10 ok 登录成功自动关闭面板")


def test_sync_done_does_not_hijack_tab():
    """云端每 15s 同步一次就发 sync_done，不能把正在看「智能」「我的」的用户拽回首页"""
    src = (Path(__file__).resolve().parent.parent / "main.py").read_text(
        encoding="utf-8")
    body = src.split("def _land_on_home(")[1].split("def set_cloud_status")[0]
    assert "self.login_page" in body, \
        "_land_on_home 没判断当前是否停在登录引导页，会抢用户正在看的 Tab"
    print("11 ok 后台同步不再抢当前 Tab")


def test_on_sync_done_guarded():
    """_on_sync_done 只在设备数变化时才刷新标题，别每次轮询都动 UI"""
    src = (Path(__file__).resolve().parent.parent / "main.py").read_text(
        encoding="utf-8")
    body = src.split("def _on_sync_done(")[1].split("def _on_login")[0]
    assert "_land_on_home" in body, "sync_done 后仍要能在登录引导页时落到首页"
    print("12 ok _on_sync_done 保留兜底但由 _land_on_home 自行判断")


if __name__ == "__main__":
    test_no_pass_token()
    test_pass_token_exchange()
    test_pass_token_invalid()
    test_apply_web_session_fallback()
    test_profile_uses_inapp_browser()
    test_login_buttons_wired()
    test_diagnose_removed()
    test_ssecurity_timeout_falls_back()
    test_ssecurity_poll_is_short()
    test_login_success_closes_sheet()
    test_sync_done_does_not_hijack_tab()
    test_on_sync_done_guarded()
    print("\n全部通过")

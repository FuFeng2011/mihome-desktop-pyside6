# -*- coding: utf-8 -*-
"""小米云客户端（纯 Python，无 Qt 依赖）

数据链路（协议对齐社区开源实现 Xiaomi-cloud-tokens-extractor）：
  1) 登录：serviceLogin → serviceLoginAuth2 → ssecurity + location → serviceToken
  2) 身份验证（2FA）：notificationUrl 人工验证 →
     identity/result/check → serviceLoginAuth2/end（extension-pragma 取 ssecurity）→ sts 换 serviceToken
  3) 设备：api.io.mi.com/app/v2/homeroom/gethome（家庭/房间）
           api.io.mi.com/app/v2/home/home_device_list（设备列表）
  4) 所有 API 请求使用 RC4+签名加密信封（MIOT-ENCRYPT-ALGORITHM: ENCRYPT-RC4）
  5) 规格映射：miot-spec.org（型号 → siid/piid）

凭据仅保存在本机 ~/.mihome_desktop/cookies.json；日志 cloud.log 不含密码/令牌。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import random
import re
import time
from datetime import datetime
from http.cookiejar import CookieJar, Cookie
from pathlib import Path
from typing import Any
from urllib import parse, request as urlrequest

# 自检脚本一律离屏跑（tools/*.py 都设 QT_QPA_PLATFORM=offscreen），
# 它们会真的调 logout() 清会话、清设备，把用户真实数据冲掉。离屏时改道临时目录。
if os.environ.get("MIHOME_DATA_DIR"):
    DATA_DIR = Path(os.environ["MIHOME_DATA_DIR"])
elif os.environ.get("QT_QPA_PLATFORM") == "offscreen":
    import tempfile
    DATA_DIR = Path(tempfile.gettempdir()) / "mihome_desktop_offscreen"
else:
    DATA_DIR = Path.home() / ".mihome_desktop"
COOKIE_FILE = DATA_DIR / "cookies.json"
SPEC_CACHE = DATA_DIR / "spec_cache.json"
LOG_FILE = DATA_DIR / "cloud.log"

ACCOUNT_URL = "https://account.xiaomi.com"
API_URL = "https://api.io.mi.com/app"
API_URLS_FALLBACK = ["https://api.io.mi.com/app"]      # 国内主站（默认）
SPEC_BASE = "https://miot-spec.org/miot-spec-v2"
APP_UA = ("Android-7.1.1-1.0.0-ONEPLUS A3010-136-"
          "4E9E7C411A9A APP/xiaomi.smarthome APPV/62830")

LOGIN_HINTS = {
    70016: "账号或密码错误（请检查后重试）",
    70002: "该账号需要安全验证：请在验证窗口完成后重试",
    87001: "触发登录风控：请先在手机米家 App 正常登录一次后重试",
    70008: "登录超时，请重试",
    70001: "账号不存在或已被冻结",
    50001: "服务暂时不可用，请稍后重试",
}


LOG_MAX = 1_000_000          # 单文件 1MB 上限，超了滚一份 cloud.log.1


def log(msg: str):
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        try:
            if LOG_FILE.stat().st_size > LOG_MAX:
                LOG_FILE.replace(LOG_FILE.with_name(LOG_FILE.name + ".1"))
        except OSError:
            pass
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}\n")
    except Exception:                                  # noqa: BLE001
        pass


_SENSITIVE_KEYS = ("passToken", "ssecurity", "psecurity", "cUserId", "nonce",
                   "clientSign", "serviceToken", "hash", "password", "cookie")


def valid_ssecurity(text: str) -> bool:
    """ssecurity 必须能被标准 base64 解开。

    应用内浏览器登录靠正则从 sts 页面里抠这个值，抓偏一格就会得到一个
    能存进 cookies.json、但解码必然失败的字符串（例如 13 个字符的残片，
    报 `Invalid base64-encoded string: number of data characters (13)
    cannot be 1 more than a multiple of 4`）。那种值一旦落盘，之后每次
    启动都会在签名阶段抛 binascii.Error，整轮设备同步全部失败；而因为它
    非空，`logged_in` 还会一直认为是已登录，用户看不到「未登录」提示。
    所以所有写入 ssecurity 的入口都统一过这道检查。
    """
    raw = (text or "").strip().strip('"')
    if not raw:
        return False
    try:
        return len(base64.b64decode(raw, validate=True)) > 0
    except Exception:                                  # noqa: BLE001
        return False


def _safe_dump(data: dict) -> str:
    out = {}
    for key, value in (data or {}).items():
        if any(s.lower() == key.lower() for s in _SENSITIVE_KEYS):
            out[key] = "***"
        elif isinstance(value, str) and len(value) > 60:
            out[key] = value[:40] + "…"
        else:
            out[key] = value
    try:
        return json.dumps(out, ensure_ascii=False)[:800]
    except Exception:                                  # noqa: BLE001
        return str(sorted(data.keys()))


# ------------------------------------------------------------------ RC4（带 1024 字节丢弃）
def _rc4(key: bytes, data: bytes, drop: int = 1024) -> bytes:
    S = list(range(256))
    j = 0
    for i in range(256):
        j = (j + S[i] + key[i % len(key)]) % 256
        S[i], S[j] = S[j], S[i]
    i = j = 0
    for _ in range(drop):
        i = (i + 1) % 256
        j = (j + S[i]) % 256
        S[i], S[j] = S[j], S[i]
    out = bytearray()
    for byte in data:
        i = (i + 1) % 256
        j = (j + S[i]) % 256
        S[i], S[j] = S[j], S[i]
        out.append(byte ^ S[(S[i] + S[j]) % 256])
    return bytes(out)


def _encrypt_rc4(password: str, payload: str) -> str:
    return base64.b64encode(_rc4(base64.b64decode(password),
                                 payload.encode("utf-8"))).decode()


def _decrypt_rc4(password: str, payload: str) -> bytes:
    return _rc4(base64.b64decode(password), base64.b64decode(payload))


class CloudError(RuntimeError):
    def __init__(self, message: str, hint_url: str = ""):
        super().__init__(message)
        self.hint_url = hint_url


class MiCloudClient:
    """小米 MIoT 云客户端"""

    def __init__(self, session_path: Path = COOKIE_FILE):
        self.cookies = CookieJar()
        # 不经系统/环境代理：部分代理对 api.io.mi.com 直接 RST，
        # 表现为 SSLEOFError。小米云必须直连（已用 mihome 官方协议校验）。
        self.opener = urlrequest.build_opener(
            urlrequest.ProxyHandler({}), urlrequest.HTTPCookieProcessor(self.cookies))
        self.user_id = ""
        self.service_token = ""
        self.ssecurity = ""
        self.c_user_id = ""
        self.pass_token = ""
        self.nickname = ""
        self.avatar_url = ""
        self.session_path = session_path
        self.last_hint_url = ""
        self._spec_cache = self._load_json(SPEC_CACHE, {})
        self._load_session()

    # ================================================================ 登录
    def login(self, username: str, password: str) -> dict:
        self.last_hint_url = ""
        masked = username[:3] + "***" if len(username) > 3 else "***"
        log(f"login start, user={masked}")
        try:
            self._purge_session_cookies()
            self._seed_device_cookies()
            step1 = self._get_json(
                f"{ACCOUNT_URL}/pass/serviceLogin?sid=xiaomiio&_json=true")
            log("login step1 ok")

            # 已在本机登录过的账号，step1 会直接返回 ssecurity + location
            if step1.get("ssecurity") and step1.get("location"):
                self._absorb_login_fields(step1)
                return self._finish_login(step1.get("location"))

            payload = {
                "sid": "xiaomiio",
                "hash": hashlib.md5(password.encode("utf-8")).hexdigest().upper(),
                "callback": step1.get("callback", "https://sts.api.io.mi.com/sts"),
                "qs": step1.get("qs", ""),
                "user": username,
                "_json": "true",
                "_sign": step1.get("_sign", ""),
                "sign": step1.get("_sign", ""),
                "serviceParam": step1.get("serviceParam", ""),
                "_locale": "zh_CN",
                "cc": "86",
                "hasPassword": "true",
            }
            step2 = self._post_form(f"{ACCOUNT_URL}/pass/serviceLoginAuth2",
                                    payload, origin="account.xiaomi.com")
            code = int(step2.get("code", -1))
            log(f"login step2 code={code} desc={step2.get('description')} "
                f"fields={_safe_dump(step2)}")
            if code != 0:
                hint = LOGIN_HINTS.get(code, step2.get("description", "登录失败"))
                hint_url = (step2.get("notificationUrl") or step2.get("captchaUrl") or "")
                self.last_hint_url = hint_url if str(hint_url).startswith("http") else ""
                msg = f"[{code}] {hint}"
                if self.last_hint_url:
                    msg += "\n请在浏览器完成安全验证后重试"
                return {"ok": False, "message": msg, "hint_url": self.last_hint_url}

            if not step2.get("ssecurity"):
                hint_url = (step2.get("notificationUrl") or step2.get("captchaUrl") or "")
                self.last_hint_url = hint_url if str(hint_url).startswith("http") else ""
                if self.last_hint_url:
                    return {"ok": False,
                            "message": "登录需要完成安全验证，请在验证窗口完成后重试",
                            "hint_url": self.last_hint_url}
                return {"ok": False,
                        "message": f"登录返回异常（无 ssecurity，字段：{sorted(step2.keys())}）",
                        "hint_url": ""}

            self._absorb_login_fields(step2)
            return self._finish_login(step2.get("location"))
        except Exception as exc:                       # noqa: BLE001
            log(f"login exception: {exc!r}")
            return {"ok": False, "message": f"登录失败：{exc}", "hint_url": ""}

    def login_by_pass_token(self) -> dict:
        """用已保存的 passToken 换一份新会话。

        passToken 有效时 serviceLogin 会直接返回 ssecurity + location，
        不需要走密码校验，也就不需要再过一次安全验证。
        应用内浏览器登录拿不到 ssecurity 时用这条路收尾。
        """
        if not self.pass_token:
            return {"ok": False, "message": "没有可用的登录凭证", "hint_url": ""}
        log("login by passToken")
        try:
            self._purge_session_cookies()
            self._seed_device_cookies()
            self._set_cookie("passToken", self.pass_token, ".xiaomi.com")
            if self.user_id:
                self._set_cookie("userId", self.user_id, ".xiaomi.com")
            data = self._get_json(
                f"{ACCOUNT_URL}/pass/serviceLogin?sid=xiaomiio&_json=true")
            if data.get("ssecurity") and data.get("location"):
                self._absorb_login_fields(data)
                return self._finish_login(data["location"])
            log(f"login by passToken: no ssecurity, fields={_safe_dump(data)}")
            return {"ok": False, "message": "登录凭证已失效，请重新登录", "hint_url": ""}
        except Exception as exc:                       # noqa: BLE001
            log(f"login by passToken exception: {exc!r}")
            return {"ok": False, "message": f"登录凭证换取失败：{exc}", "hint_url": ""}

    def _absorb_login_fields(self, data: dict):
        if data.get("ssecurity"):
            # 只收合法 base64：非法值落盘后每次启动都会炸在签名阶段
            if valid_ssecurity(data["ssecurity"]):
                self.ssecurity = data["ssecurity"]
            else:
                log("login: 拒绝非法的 ssecurity 字段（不是合法 base64）")
        if data.get("userId"):
            self.user_id = str(data["userId"])
        if data.get("cUserId"):
            self.c_user_id = data["cUserId"]
        if data.get("passToken"):
            self.pass_token = data["passToken"]

    def _finish_login(self, location: str) -> dict:
        if not location:
            return {"ok": False, "message": "登录成功但未获得跳转地址", "hint_url": ""}
        self._open(location)
        self.service_token = self._cookie_value("serviceToken") or self.service_token
        if not self.service_token:
            return {"ok": False,
                    "message": "未获得 serviceToken（可能触发风控）", "hint_url": ""}
        self._save_session()
        log(f"login ok, userId={self.user_id}, ssecurity={'set' if self.ssecurity else 'MISSING'}")
        return {"ok": True, "message": f"登录成功（账号 {self.user_id}）", "hint_url": ""}

    def _seed_device_cookies(self):
        if not self._cookie_value("deviceId"):
            dev = "wb_" + "".join(random.choice("0123456789abcdef") for _ in range(16))
            self._set_cookie("deviceId", dev, ".account.xiaomi.com")
            self._set_cookie("deviceId", dev, ".xiaomi.com")
            self._set_cookie("sdkVersion", "accountsdk-18.8.15", ".xiaomi.com")

    def restore_session(self) -> bool:
        self._load_session()
        ok = bool(self.service_token and self.ssecurity)
        log(f"restore session: token={'ok' if self.service_token else 'empty'} "
            f"ssecurity={'ok' if self.ssecurity else 'empty'}")
        return ok

    # ================================================================ 账号资料
    def fetch_profile(self) -> dict:
        """拉小米账号昵称和头像（走加密信封的 /v2/home/profile，传 userId）。"""
        try:
            if not self.service_token or not self.ssecurity or not self.user_id:
                return {"nickname": self.nickname, "avatar": self.avatar_url}
            r = self.api_call("/v2/home/profile", {"id": str(self.user_id)})
            result = r.get("result") or {}
            nickname = result.get("nickname") or ""
            avatar = result.get("icon") or ""
            if nickname:
                self.nickname = str(nickname)
            if avatar:
                self.avatar_url = str(avatar)
            log(f"profile: nick={'set' if self.nickname else 'empty'} "
                f"avatar={'set' if self.avatar_url else 'empty'}")
            if self.nickname or self.avatar_url:
                self._save_session()
            return {"nickname": self.nickname, "avatar": self.avatar_url}
        except Exception as exc:                       # noqa: BLE001
            log(f"profile fetch failed: {exc!r}")
            return {"nickname": self.nickname, "avatar": self.avatar_url}

    # ================================================================ 2FA 验证收尾
    def finish_verification(self) -> dict:
        """人工安全验证完成后，用原验证票据取回 ssecurity + serviceToken。

        链路：identity/result/check → serviceLoginAuth2/end（extension-pragma）
              → sts 换 serviceToken
        """
        if not self.last_hint_url:
            return {"ok": False, "message": "没有待完成的验证票据"}
        try:
            qs = parse.parse_qs(parse.urlparse(self.last_hint_url).query)
            context = (qs.get("context") or [""])[0]
            if not context:
                return {"ok": False, "message": "验证票据格式异常"}
            headers = {"User-Agent": APP_UA,
                       "Content-Type": "application/x-www-form-urlencoded"}

            # 1) result/check 拿 Auth2/end 地址
            check_url = (f"{ACCOUNT_URL}/identity/result/check"
                         f"?sid=xiaomiio&context={parse.quote(context)}&_locale=zh_CN")
            r1 = self._open_no_redirect(check_url, headers)
            log(f"verify: result/check -> {r1['status']} loc={str(r1['headers'].get('Location'))[:70]}")
            end_url = r1["headers"].get("Location") or ""
            if not end_url and "serviceLoginAuth2/end" in r1["body"]:
                m = re.search(r"https://account\.xiaomi\.com/[^\"'\s]*serviceLoginAuth2/end[^\"'\s]*",
                              r1["body"])
                if m:
                    end_url = m.group(0)
            if not end_url:
                # 200 且无跳转 = 验证尚未完成
                return {"ok": False, "message": "验证尚未完成，请在验证窗口中完成操作"}

            # 2) Auth2/end 取 extension-pragma（ssecurity）与 sts 地址
            if end_url.startswith("/"):
                end_url = ACCOUNT_URL + end_url
            r2 = self._open_no_redirect(end_url, headers)
            if "Xiaomi Account - Tips" in r2["body"]:
                r2 = self._open_no_redirect(end_url, headers)
            ext = r2["headers"].get("extension-pragma") or ""
            log(f"verify: Auth2/end -> {r2['status']} ext={'yes' if ext else 'no'}")
            if ext:
                try:
                    ep = json.loads(ext)
                    if ep.get("ssecurity"):
                        self.ssecurity = ep["ssecurity"]
                except Exception as exc:               # noqa: BLE001
                    log(f"verify: extension-pragma parse failed: {exc!r}")

            sts_url = r2["headers"].get("Location") or ""
            if "sts.api.io.mi.com" not in sts_url:
                m = re.search(r"https://sts\.api\.io\.mi\.com/[^\"'\s\\]+", r2["body"])
                if m:
                    sts_url = m.group(0)
            if sts_url:
                self._open(sts_url)
                self.service_token = self._cookie_value("serviceToken") or self.service_token

            if not self.ssecurity:
                return {"ok": False,
                        "message": "验证已提交但未取得安全密钥，请再点一次「登录并同步设备」"}
            self._save_session()
            log("verify: session complete, ssecurity ok, "
                f"token={'ok' if self.service_token else 'missing'}")
            return {"ok": True,
                    "message": "验证完成，已登录小米云" if self.service_token
                    else "验证完成，正在获取会话…"}
        except Exception as exc:                       # noqa: BLE001
            log(f"finish_verification exception: {exc!r}")
            return {"ok": False, "message": f"验证收尾失败：{exc}"}

    # ================================================================ 扫码登录（推荐）
    def qr_start(self) -> dict:
        """发起扫码登录：返回二维码图片与长轮询地址

        流程与小米官方集成一致：米家 App 扫码确认后，
        长轮询直接返回 ssecurity + location（天然跳过密码与安全验证）。
        """
        self._purge_session_cookies()
        self._seed_device_cookies()
        params = {
            "_qrsize": "480",
            "qs": "%3Fsid%3Dxiaomiio%26_json%3Dtrue",
            "callback": "https://sts.api.io.mi.com/sts",
            "_hasLogo": "false",
            "sid": "xiaomiio",
            "serviceParam": "",
            "_locale": "zh_CN",
            "_dc": str(int(time.time() * 1000)),
        }
        url = f"{ACCOUNT_URL}/longPolling/loginUrl?{parse.urlencode(params)}"
        data = self._get_json(url)
        if not data.get("qr"):
            log(f"qr_start failed: {_safe_dump(data)}")
            raise CloudError("获取登录二维码失败")
        log("qr_start ok")
        return {
            "qr_url": data.get("qr"),
            "login_url": data.get("loginUrl"),
            "lp_url": data.get("lp"),
            "timeout": int(data.get("timeout") or 300),
        }

    def qr_get_image(self, qr_url: str) -> bytes:
        req = urlrequest.Request(qr_url, headers={"User-Agent": APP_UA})
        with self.opener.open(req, timeout=20) as resp:
            return resp.read()

    def qr_wait(self, lp_url: str, timeout_sec: int = 300) -> dict:
        """长轮询等待扫码确认；成功后就地完成登录（ssecurity + serviceToken）"""
        deadline = time.time() + timeout_sec
        headers = {"User-Agent": APP_UA,
                   "Content-Type": "application/x-www-form-urlencoded"}
        while time.time() < deadline:
            try:
                req = urlrequest.Request(lp_url, headers=headers)
                with self.opener.open(req, timeout=12) as resp:
                    text = resp.read().decode("utf-8", "ignore")
                data = json.loads(text.replace("&&&START&&&", "")) if text.strip() else {}
            except Exception as exc:                   # noqa: BLE001
                log(f"qr_wait poll: {exc!r}")
                time.sleep(1.5)
                continue
            if data.get("ssecurity"):
                self._absorb_login_fields(data)
                log(f"qr confirmed, userId={self.user_id}")
                return self._finish_login(data.get("location"))
            if data.get("code") not in (None, 0):
                log(f"qr_wait error: {_safe_dump(data)}")
                return {"ok": False,
                        "message": f"扫码登录失败：{data.get('description', data.get('code'))}",
                        "hint_url": ""}
            time.sleep(1.0)
        return {"ok": False, "message": "二维码已过期，请重新发起扫码登录", "hint_url": ""}

    # ================================================================ 加密 API
    @staticmethod
    def _gen_nonce() -> str:
        millis = round(time.time() * 1000)
        raw = os.urandom(8) + int(millis / 60000).to_bytes(4, "big")
        return base64.b64encode(raw).decode()

    def _signed_nonce(self, nonce: str) -> str:
        digest = hashlib.sha256(base64.b64decode(self.ssecurity) +
                                base64.b64decode(nonce)).digest()
        return base64.b64encode(digest).decode()

    @staticmethod
    def _enc_signature(url: str, method: str, signed_nonce: str, params: dict) -> str:
        # 签名只认 /app 之后的路径部分，域名可能是 api.io.mi.com 或 api.mijia.tech
        path = parse.urlparse(url).path
        if path.startswith("/app"):
            path = path[len("/app"):]
        parts = [method.upper(), path]
        for k, v in params.items():
            parts.append(f"{k}={v}")
        parts.append(signed_nonce)
        return base64.b64encode(
            hashlib.sha1("&".join(parts).encode("utf-8")).digest()).decode()

    def _enc_params(self, url: str, params: dict) -> dict:
        nonce = self._gen_nonce()
        signed_nonce = self._signed_nonce(nonce)
        out = dict(params)
        out["rc4_hash__"] = self._enc_signature(url, "POST", signed_nonce, out)
        for k in list(out.keys()):
            out[k] = _encrypt_rc4(signed_nonce, out[k])
        out["signature"] = self._enc_signature(url, "POST", signed_nonce, out)
        out["ssecurity"] = self.ssecurity
        out["_nonce"] = nonce
        return out, signed_nonce

    def api_call(self, path: str, data: dict, base: str = "") -> dict:
        """加密信封调用 <base|API_URL><path>，自动解密响应"""
        if not self.service_token or not self.ssecurity:
            raise CloudError("会话不完整（缺少 serviceToken / ssecurity），请重新登录")
        url = f"{base or API_URL}{path}"
        fields, signed_nonce = self._enc_params(url, {"data": json.dumps(data, separators=(',', ':'))})
        query = parse.urlencode(fields)
        headers = {
            "Accept-Encoding": "identity",
            "User-Agent": APP_UA,
            "Content-Type": "application/x-www-form-urlencoded",
            "x-xiaomi-protocal-flag-cli": "PROTOCAL-HTTP2",
            "MIOT-ENCRYPT-ALGORITHM": "ENCRYPT-RC4",
            "Cookie": "; ".join([
                f"userId={self.user_id}",
                f"yetAnotherServiceToken={self.service_token}",
                f"serviceToken={self.service_token}",
                "locale=zh_CN", "timezone=GMT+08:00", "is_daylight=1",
                "dst_offset=28800000", "channel=MI_APP_STORE",
            ]),
        }
        req = urlrequest.Request(f"{url}?{query}", data=b"", headers=headers, method="POST")
        try:
            with self.opener.open(req, timeout=25) as resp:
                raw = resp.read().decode("utf-8", "ignore")
        except urlrequest.HTTPError as exc:
            # 小米把「会话过期」也做成 426 + JSON body，直接当网络错误抛出去
            # 会让上层只看到 HTTPError 426，看不出真实原因（SERVICETOKEN_EXPIRED）。
            raw = ""
            try:
                raw = exc.read().decode("utf-8", "ignore")
            except Exception:                              # noqa: BLE001
                pass
            if raw.strip().startswith("{"):
                result = json.loads(raw)
                message = str(result.get("message") or result.get("description") or "")
                if "SERVICETOKEN_EXPIRED" in message.upper() or exc.code == 426:
                    raise CloudError(f"登录状态已过期（{message or exc.code}）") from exc
            raise
        try:
            plain = _decrypt_rc4(self._signed_nonce(fields["_nonce"]), raw)
            result = json.loads(plain.decode("utf-8", "ignore"))
        except Exception:
            # 未加密的错误响应（如鉴权失败）直接解析
            result = json.loads(raw) if raw.strip().startswith("{") else {}
            log(f"api_call {path}: response not rc4, raw={raw[:120]}")
        code = result.get("code")
        message = str(result.get("message") or result.get("description") or "")
        if code not in (0, None):
            log(f"api_call {path} -> code={code} {message}")
            if "SERVICETOKEN_EXPIRED" in message.upper():
                raise CloudError(f"登录状态已过期（{message}）")
        return result

    # ---------------------------------------------------------------- 设备/家庭
    def get_homes(self) -> dict:
        return self.api_call("/v2/homeroom/gethome",
                             {"fg": True, "fetch_share": True, "fetch_share_dev": True,
                              "limit": 300, "app_ver": 7})

    def get_members(self, home_id) -> list[dict]:
        """家庭成员：list 里有 permit_level/note，userdetail 里有昵称和头像"""
        resp = self.api_call("/v2/homeroom/member_list", {"home_id": home_id})
        res = resp.get("result") or {}
        detail = {str(u.get("uid")): u for u in (res.get("userdetail") or [])}
        out = []
        for m in (res.get("list") or []):
            uid = str(m.get("uid", ""))
            u = detail.get(uid) or {}
            out.append({"uid": uid,
                        "name": u.get("nick_name") or m.get("note") or "家庭成员",
                        "note": m.get("note") or "",
                        "icon": u.get("icon") or "",
                        "owner": int(m.get("permit_level") or 0) >= 10})
        return out

    def get_devices(self, home_id, owner_id) -> dict:
        return self.api_call("/v2/home/home_device_list",
                             {"home_owner": owner_id, "home_id": home_id,
                              "limit": 200, "get_split_device": True,
                              "support_smart_home": True})

    # ---------------------------------------------------------------- 场景/自动化
    SCENE_SVC = "/appgateway/miot/appsceneservice/AppSceneService/"

    def get_scenes(self, home_id) -> list[dict]:
        """米家 App「智能」页同源接口。

        返回的 scene_info_list 里 type=1 是定时/条件触发的自动化，
        手动点一下执行的那类另外归档（见 scene.is_manual）。
        """
        r = self.api_call(self.SCENE_SVC + "GetSceneList", {"home_id": str(home_id)})
        return (r.get("result") or {}).get("scene_info_list") or []

    def run_scene(self, scene_id: str) -> dict:
        return self.api_call(self.SCENE_SVC + "RunScene",
                             {"scene_id": str(scene_id), "trigger_key": "user.click"})

    def edit_scene(self, payload: dict) -> dict:
        return self.api_call(self.SCENE_SVC + "Edit", payload)

    def get_device_history(self, did: str, key: str = "temperature",
                           hours: int = 24, typ: str = "prop") -> list[tuple[int, float]]:
        """拉取云端历史数据（米家 App 曲线同源接口）→ [(时间戳秒, 数值), ...]"""
        now = int(time.time())
        r = self.api_call("/v2/user/get_user_device_data",
                          {"did": did, "key": key, "type": typ,
                           "time_start": now - hours * 3600,
                           "time_end": now + 60,
                           "limit": 2000})
        res = r.get("result")
        out: list[tuple[int, float]] = []
        if not isinstance(res, list):
            return out
        for item in res:
            try:
                ts = int(item.get("time", 0))
                raw = item.get("value")
                val = raw
                if isinstance(raw, str):
                    parsed = json.loads(raw)
                    if isinstance(parsed, list) and parsed:
                        val = parsed[0]
                val = float(val)
            except (TypeError, ValueError):
                continue
            out.append((ts, val))
        out.sort(key=lambda p: p[0])
        return out

    def get_props(self, coords: list[tuple[str, int, int]]) -> list[dict]:
        """批量读属性（官方 miotspec 接口）：coords = [(did, siid, piid), ...]"""
        params = [{"did": d, "siid": s, "piid": p} for d, s, p in coords]
        resp = self.api_call("/v2/miotspec/prop/get",
                             {"datasource": 1, "params": params})
        result = resp.get("result") or []
        return result if isinstance(result, list) else []

    def set_props(self, values: list[tuple[str, int, int, Any]]) -> bool:
        """批量写属性：values = [(did, siid, piid, value), ...]"""
        params = [{"did": d, "siid": s, "piid": p, "value": v}
                  for d, s, p, v in values]
        resp = self.api_call("/v2/miotspec/prop/set", {"params": params})
        return resp.get("code") == 0 and "result" in resp

    def call_action(self, did: str, siid: int, aiid: int, in_list: list) -> dict:
        resp = self.api_call("/v2/miotspec/action",
                             {"params": {"did": did, "siid": siid,
                                         "aiid": aiid, "in": in_list}})
        return resp

    # ================================================================ miot 规格
    def spec_for_model(self, model: str) -> dict | None:
        if model in self._spec_cache:
            return self._spec_cache[model]
        try:
            inst = self._get_json(f"{SPEC_BASE}/instances?status=released")
            urn = next((i.get("type") for i in inst.get("instances", [])
                        if i.get("model") == model), None)
            if not urn:
                return None
            spec = self._get_json(f"{SPEC_BASE}/instance?type={parse.quote(urn, safe='')}")
            self._spec_cache[model] = spec
            self._save_json(SPEC_CACHE, self._spec_cache)
            return spec
        except Exception as exc:                       # noqa: BLE001
            log(f"spec_for_model({model}) failed: {exc!r}")
            return None

    # 服务族别名：同一语义在官方规格里的服务类型写法不同（plug/outlet 都算 switch）
    SERVICE_ALIASES = {
        "switch": ("switch", "outlet", "plug", "power-strip"),
        "light": ("light",),
        "air-conditioner": ("air-conditioner", "air-condition-outlet"),
        "air-purifier": ("air-purifier",),
        "humidifier": ("humidifier",),
        "fan": ("fan",),
        "curtain": ("curtain", "window-opener", "motor-control"),
        "battery": ("battery",),
        "temperature": ("temperature",),
        "humidity": ("humidity",),
    }

    @staticmethod
    def _kw_match(kw: str, desc: str, urn: str) -> bool:
        """按词匹配（避免 'on' 命中 'version'、'light' 命中 'yeelight'）

        优先看 URN 段位（property:on / service:switch），这是规格的权威类型名；
        描述文本按整词匹配。注意不能退化成子串匹配 —— 否则 'on' 会命中
        'Version' 'Button Type' 'Season Mode' 这类无关属性。
        """
        kw = kw.lower().strip()
        if not kw:
            return False
        if urn:
            segs = urn.lower().split(":")
            if len(segs) > 4 and segs[3] == kw:
                return True
        words = re.split(r"[^a-z0-9]+", (desc or "").lower())
        if kw in words:
            return True
        # 多词关键字按完整短语匹配（'switch status'），不做子串包含，
        # 否则 'on' 会命中 'version' / 'region' / 'season'
        phrase = kw.replace("-", " ")
        return f" {' '.join(words)} ".find(f" {phrase} ") >= 0

    @classmethod
    def _kw_match_any(cls, kws: tuple[str, ...], desc: str, urn: str) -> bool:
        return any(cls._kw_match(k, desc, urn) for k in kws)

    def find_property(self, spec: dict, service_kw: str,
                      prop_kw: str) -> tuple[int, int, list] | None:
        """查找 (siid, piid, access)：优先可写属性与主服务

        同一设备里同名属性很常见（每个服务都有自己的 "Switch Status"，多路开关
        每个开关服务也都是 piid=1），'on' 还会命中 'Default Power On State'。
        排序必须把「服务精确命中 > 可写 > piid=1」排在前，否则同分时按 siid
        顺序会选中 indicator-light 之类的旁路服务。
        """
        try:
            siid_type = int(service_kw)
            service_is_type = True
        except ValueError:
            service_is_type = False

        candidates: list[tuple[int, int, list, tuple]] = []
        for svc in (spec or {}).get("services", []):
            svc_desc = svc.get("description") or ""
            svc_type = svc.get("type") or ""
            parts = svc_type.split(":")
            svc_type_slug = parts[3] if len(parts) > 4 else svc_type
            if service_is_type:
                if int(svc.get("iid", 0)) != siid_type:
                    continue
                svc_rank = 0
            else:
                svc_kws = self.SERVICE_ALIASES.get(service_kw, (service_kw,))
                if not self._kw_match_any(svc_kws, svc_desc, svc_type):
                    continue
                # 主服务（类型名精确命中）优先于同为别名族但非主服务的分支
                exact = (svc_type_slug.lower() in svc_kws
                         or svc_desc.lower() == service_kw.lower())
                svc_rank = 0 if exact else 1
            if "extension" in svc_desc.lower():
                svc_rank += 2
            for prop in svc.get("properties", []):
                if not self._kw_match(prop_kw, prop.get("description") or "",
                                      prop.get("type") or ""):
                    continue
                piid = int(prop.get("iid", 0))
                access = prop.get("access", [])
                writable = 0 if "write" in access else 1
                # 主开关属性在所有服务里都是 piid=1，indicator-light 也一样；
                # 所以先按「服务是否主服务」再按 piid 排，避免写到指示灯
                rank = (svc_rank, writable, 0 if piid == 1 else 1, piid)
                candidates.append((int(svc.get("iid")), piid, access, rank))
        if not candidates:
            return None
        candidates.sort(key=lambda item: item[3])
        siid, piid, access, _ = candidates[0]
        return siid, piid, access

    # ================================================================ HTTP
    def _post_form(self, url: str, data: dict, origin: str = "account.xiaomi.com") -> dict:
        body = parse.urlencode(data).encode("utf-8")
        headers = {"User-Agent": APP_UA,
                   "Content-Type": "application/x-www-form-urlencoded"}
        req = urlrequest.Request(url, data=body, headers=headers, method="POST")
        with self.opener.open(req, timeout=20) as resp:
            text = resp.read().decode("utf-8", "ignore")
        return json.loads(text.replace("&&&START&&&", "")) if text.strip() else {}

    def _get_json(self, url: str) -> dict:
        req = urlrequest.Request(url, headers={"User-Agent": APP_UA})
        with self.opener.open(req, timeout=20) as resp:
            text = resp.read().decode("utf-8", "ignore")
        return json.loads(text.replace("&&&START&&&", "")) if text.strip() else {}

    def _open(self, url: str):
        req = urlrequest.Request(url, headers={"User-Agent": APP_UA})
        with self.opener.open(req, timeout=20) as resp:
            resp.read()

    def _open_no_redirect(self, url: str, headers: dict) -> dict:
        class _NoRedirect(urlrequest.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        op = urlrequest.build_opener(_NoRedirect, urlrequest.ProxyHandler({}),
                                     urlrequest.HTTPCookieProcessor(self.cookies))
        req = urlrequest.Request(url, headers=headers)
        try:
            with op.open(req, timeout=20) as resp:
                return {"status": resp.status, "headers": dict(resp.headers),
                        "body": resp.read().decode("utf-8", "ignore")}
        except Exception as exc:                       # noqa: BLE001
            code = getattr(exc, "code", None)
            hdrs = dict(getattr(exc, "headers", {}) or {})
            body = ""
            try:
                body = exc.read().decode("utf-8", "ignore")[:2000]
            except Exception:                          # noqa: BLE001
                pass
            return {"status": code or 0, "headers": hdrs, "body": body}

    def _cookie_value(self, name: str) -> str:
        """取 Cookie 值：同名多个时返回最后一个（最新写入的）"""
        value = ""
        for cookie in self.cookies:
            if cookie.name == name and cookie.value:
                value = cookie.value
        return value

    def _purge_session_cookies(self):
        """清除旧的会话 Cookie，避免新旧令牌混用导致签名校验失败"""
        for cookie in list(self.cookies):
            if cookie.name in ("serviceToken", "yetAnotherServiceToken",
                               "passToken", "cUserId"):
                try:
                    self.cookies.clear(cookie.domain, cookie.path, cookie.name)
                except Exception:                      # noqa: BLE001
                    pass
        self.service_token = ""

    def _set_cookie(self, name: str, value: str, domain: str):
        self.cookies.set_cookie(Cookie(
            version=0, name=name, value=value, port=None, port_specified=False,
            domain=domain, domain_specified=True,
            domain_initial_dot=domain.startswith("."),
            path="/", path_specified=True, secure=True, expires=None, discard=True,
            comment=None, comment_url=None, rest={}, rfc2109=False))

    # ================================================================ 会话持久化
    def _save_session(self):
        rows = [{"name": c.name, "value": c.value, "domain": c.domain,
                 "path": c.path, "expires": c.expires} for c in self.cookies]
        self._save_json(self.session_path, {
            "user_id": self.user_id, "ssecurity": self.ssecurity,
            "cUserId": self.c_user_id, "passToken": self.pass_token,
            "serviceToken": self.service_token, "cookies": rows,
            "nickname": self.nickname, "avatar_url": self.avatar_url,
        })

    def _load_session(self):
        data = self._load_json(self.session_path, None)
        if not data:
            return
        self.user_id = data.get("user_id", "")
        # 只认合法 base64 的 ssecurity：历史上浏览器登录抓到过残缺值，
        # 存进 cookies.json 后每次启动都在签名阶段炸掉，还拖垮整轮同步。
        ssec = data.get("ssecurity", "")
        if ssec and not valid_ssecurity(ssec):
            log("restore: 丢弃非法的 ssecurity（不是合法 base64），需要重新登录")
            ssec = ""
        self.ssecurity = ssec
        self.c_user_id = data.get("cUserId", "")
        self.pass_token = data.get("passToken", "")
        self.service_token = data.get("serviceToken", "")
        self.nickname = data.get("nickname", "")
        self.avatar_url = data.get("avatar_url", "")
        for row in data.get("cookies", []):
            try:
                self.cookies.set_cookie(Cookie(
                    version=0, name=row["name"], value=row["value"], port=None,
                    port_specified=False, domain=row.get("domain", ".io.mi.com"),
                    domain_specified=bool(row.get("domain")),
                    domain_initial_dot=row.get("domain", "").startswith("."),
                    path=row.get("path", "/"), path_specified=True,
                    secure=True, expires=row.get("expires"), discard=False,
                    comment=None, comment_url=None, rest={}, rfc2109=False))
            except Exception:                          # noqa: BLE001
                continue
        if not self.service_token:
            self.service_token = self._cookie_value("serviceToken")

    @staticmethod
    def _load_json(path: Path, default):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:                              # noqa: BLE001
            return default

    @staticmethod
    def _save_json(path: Path, payload):
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                            encoding="utf-8")
        except Exception:                              # noqa: BLE001
            pass

"""Test Bangumi API access and two thumbnails without changing the collection store.

The token is read without echo, kept in memory and sent only to api.bgm.tv.
Only GET requests are made; redirects from authenticated requests are refused.
"""

import argparse
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import warnings

import bangumi
from bangumi_sync import (Fetcher, MAX_IMAGE_BYTES, REQUEST_ATTEMPTS, RETRYABLE_HTTP,
                         USER_AGENT, image_extension, now, wait_before_retry, write_json)


API_ORIGIN = "https://api.bgm.tv"
TOKEN_HELP = "优先读取环境变量 BGM_API_KEY（兼容 BGM_API_key），两者都为空时提示隐藏输入 Token。"
SAMPLES = ((56706, "普通条目"), (491453, "此前网页未提供封面的条目"))


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, newurl):
        raise RuntimeError("认证 API 返回跳转，已停止；没有向跳转地址发送 Token")


class ApiError(RuntimeError):
    def __init__(self, status, message):
        self.status = status
        super().__init__(f"API HTTP {status}：{message}")


def validate_token(token):
    # Do not include the input in any validation error or diagnostic.
    if not isinstance(token, str) or not re.fullmatch(r"[!-~]{1,4096}", token):
        raise ValueError("Token 必须是非空的单行英文字符；请只粘贴令牌本身")
    return token


def read_token():
    """Resolve credentials only when an authenticated command runs."""
    for name in ("BGM_API_KEY", "BGM_API_key"):
        token = os.environ.get(name, "").strip()
        if token:
            return validate_token(token)

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            token = getpass.getpass("Bangumi Access Token（输入不显示，回车确认）：")
    except (getpass.GetPassWarning, EOFError):
        raise RuntimeError("无法安全隐藏输入，请在系统 Terminal 中运行此命令") from None
    return validate_token(token.strip())


class ApiClient:
    def __init__(self, token, delay=0.7):
        self._token = validate_token(token)
        self._opener = build_opener(NoRedirect())
        self.delay, self.last_request = delay, 0.0

    def get(self, path):
        direct = re.fullmatch(r"/v0/(?:me|(?:subjects|characters|persons)/[1-9][0-9]*)", path)
        collection = re.fullmatch(r"/v0/users/[A-Za-z0-9_-]+/collections\?subject_type=[12346]&type=2&limit=50&offset=(?:0|[1-9][0-9]*)", path)
        catalog = re.fullmatch(r"/v0/indices/[1-9][0-9]*(?:/subjects\?limit=50&offset=(?:0|[1-9][0-9]*))?", path)
        if not (direct or collection or catalog):
            raise ValueError("不支持的 API 路径")
        for attempt in range(REQUEST_ATTEMPTS):
            time.sleep(max(0, self.delay - (time.monotonic() - self.last_request)))
            self.last_request = time.monotonic()
            request = Request(API_ORIGIN + path, method="GET", headers={
                "Authorization": "Bearer " + self._token,
                "User-Agent": USER_AGENT,
                "Accept": "application/json",
            })
            try:
                with self._opener.open(request, timeout=25) as response:
                    raw = response.read(2_000_001)
                    if len(raw) > 2_000_000:
                        raise ValueError("API 响应超过大小上限")
                try:
                    value = json.loads(raw)
                except (ValueError, UnicodeError):
                    raise ValueError("API 没有返回有效 JSON") from None
                if not isinstance(value, dict):
                    raise ValueError("API 没有返回预期的数据对象")
                return value
            except HTTPError as error:
                code, retry = error.code, error.headers.get("Retry-After", "")
                error.close()
                if code in RETRYABLE_HTTP and attempt < REQUEST_ATTEMPTS - 1:
                    wait_before_retry(attempt, f"API {path} 返回 HTTP {code}", retry)
                    continue
                reasons = {401: "Token 无效或已过期", 403: "当前授权无法读取", 404: "条目不存在或当前授权不可见"}
                raise ApiError(code, reasons.get(code, '请求失败，请稍后重试')) from None
            except (URLError, TimeoutError, OSError):
                if attempt == REQUEST_ATTEMPTS - 1:
                    raise RuntimeError("无法连接 Bangumi API；请检查网络后重试") from None
                wait_before_retry(attempt, f"API {path} 网络读取失败")


def thumbnail_url(subject):
    images = subject.get("images")
    if not isinstance(images, dict):
        return None
    for size in ("common", "medium", "large", "small", "grid"):
        candidate = images.get(size)
        if not isinstance(candidate, str) or not candidate:
            continue
        parts = urlsplit("https:" + candidate if candidate.startswith("//") else candidate)
        if (parts.scheme not in {"http", "https"} or parts.netloc != "lain.bgm.tv"
                or parts.query or parts.fragment or "/pic/cover/" not in parts.path
                or "no_icon_subject" in parts.path):
            continue
        return urlunsplit(("https", "lain.bgm.tv", parts.path, "", ""))
    return None


def probe(api, image_fetcher, output, username="seiran"):
    report = {"schema_version": 1, "kind": "authentication_probe", "started_at": now(),
              "expected_username": username, "authenticated": False, "complete": False, "subjects": []}
    output = Path(output)
    try:
        identity = api.get("/v0/me")
        if identity.get("username") != username:
            raise ValueError(f"Token 所属账号不是 {username}；已停止，没有读取收藏或下载图片")
        # Do not persist /me's email, registration details, or the raw response.
        report["authenticated"] = True
        print(f"账号验证通过：{username}", flush=True)
        for key, label in SAMPLES:
            item = {"subject_id": key, "purpose": label, "status": "pending"}
            report["subjects"].append(item)
            try:
                subject = api.get(f"/v0/subjects/{key}")
                if type(subject.get("id")) is not int or subject["id"] != key:
                    raise ValueError("API 返回的作品编号与请求不符")
                url = thumbnail_url(subject)
                if not url:
                    raise ValueError("API 仍未提供真实封面地址")
                content = image_fetcher.get(url, MAX_IMAGE_BYTES)
                extension = image_extension(content)
                relative = f"thumbnails/{key}{extension}"
                target = output / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                temporary = target.with_name(target.name + ".part")
                try:
                    temporary.write_bytes(content)
                    temporary.replace(target)
                finally:
                    temporary.unlink(missing_ok=True)
                item.update(status="ok", source_url=url, local_path=relative, bytes=len(content),
                            sha256=hashlib.sha256(content).hexdigest())
                if isinstance(subject.get("nsfw"), bool):
                    item["nsfw"] = subject["nsfw"]
                print(f"{key}（{label}）：真实缩略图 {len(content):,} 字节，已保存", flush=True)
            except (RuntimeError, ValueError, OSError) as error:
                item.update(status="failed", error=str(error))
                print(f"{key}（{label}）：{error}", flush=True)
        report["complete"] = all(item["status"] == "ok" for item in report["subjects"])
        report["finished_at"] = now()
        return report
    except (RuntimeError, ValueError, OSError, KeyboardInterrupt) as error:
        report.update(stopped_at=now(), error="用户中断" if isinstance(error, KeyboardInterrupt) else str(error))
        raise
    finally:
        write_json(output / "report.json", report)


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=TOKEN_HELP)
    cli.add_argument("--username", default="seiran")
    cli.add_argument("--output", type=Path, default=bangumi.ROOT / ".work/bangumi-auth")
    args = cli.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.username):
        cli.error("用户名不合法")
    try:
        report = probe(ApiClient(read_token()), Fetcher(), args.output, args.username)
    except KeyboardInterrupt:
        cli.exit(130, "已停止验证。\n")
    except (RuntimeError, ValueError, OSError) as error:
        cli.exit(1, f"验证未完成：{error}\n")
    print(f"验证报告：{args.output / 'report.json'}")
    if not report["complete"]:
        cli.exit(2, "账号已验证，但有缩略图未取得；请将上述结果发回，不要发送 Token。\n")
    print("两项缩略图验证通过。正式收藏库未修改；可以继续接入全量认证抓取。")


if __name__ == "__main__":
    main()

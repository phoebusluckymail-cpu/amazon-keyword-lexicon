"""SIF 接口客户端 —— 限速、退避、配额记账、0 点自检。

密钥获取顺序：环境变量 SIF_TOKEN → <skill>/.token → 旧项目脚本里的 TOKEN 常量。
不要把密钥写进本文件。

用法：
    python sif_client.py --check US UK     # 配额 + 数据就绪（0 点，不扣费）
    python sif_client.py --quota           # 只看配额
    python sif_client.py --call UK batchAsinDetail --body '{"asins":["B0..."]}'

被 fetch_plan.py 作为库引用：call(site, path, body=..., params=...)
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

BASE = "https://sbappstoreapi.ziniao.com/sif-proxy/%s/api/search/external/v2/"
SUPPORTED = ["US", "UK", "DE", "FR", "IT", "ES", "JP", "CA", "MX", "AU", "SA", "AE", "BR"]

CST = timezone(timedelta(hours=8))
HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(HERE)
LEDGER = os.environ.get("SIF_LEDGER", os.path.join(SKILL_ROOT, "logs", "sif_calls.jsonl"))

# 实测计费单位（重点：不是「点/请求」，逐接口不同）
COST = {
    "asinKeywordsSimpleGroupByWeekly": ("per_asin", 1),
    "asinKeywordsSimpleGroupByMonthly": ("per_asin", 1),
    "asinKeywordsSimpleGroupByDaily": ("per_asin", 1),
    "batchAsinDetail": ("per_asin", 1),
    "batchAsinPrice": ("per_asin", 2),
    "getAsinRelationship": ("per_asin", 0.1),
    "asinsHistorySales": ("per_request", 1),
    "asinsHistorySalesDaliy": ("per_asin", 1),
    "variantLastSales": ("per_request", 1),
    "timeMachine/asinOpTrafficTrend": ("per_request", 1),
    "asinKeywordTypeHistory": ("per_request", 1),
    "estSearchesHistory": ("per_keyword", 1),
    "keywordConversionLast": ("per_keyword", 1),
    "queryAbaHistory": ("per_request", 1),
    "getActiveQuotaList": ("free", 0),
    "getSifLastDataTime": ("free", 0),
}

# 实测批量上限
LIMIT = {
    "asinKeywordsSimpleGroupByWeekly": 50,
    "asinKeywordsSimpleGroupByMonthly": 50,
    "asinKeywordsSimpleGroupByDaily": 50,
    "batchAsinDetail": 100,
    "batchAsinPrice": 5,
    "getAsinRelationship": 500,
    "asinsHistorySales": 10,
    "asinsHistorySalesDaliy": 1,
    "variantLastSales": 1,
    "timeMachine/asinOpTrafficTrend": 1,
}


# ---------------------------------------------------------------- token

def load_token() -> str:
    tok = os.environ.get("SIF_TOKEN", "").strip()
    if tok:
        return tok
    for p in (os.path.join(SKILL_ROOT, ".token"), os.path.join(HERE, ".token")):
        if os.path.exists(p):
            tok = open(p, encoding="utf-8").read().strip()
            if tok:
                return tok
    for p in (
        r"C:\Users\lyh\Documents\ChatGPT\AI关键词词库搭建\fetch_reverse_api.py",
        r"C:\Users\lyh\Documents\ChatGPT\AI关键词词库搭建\analysis\t_api_probe.py",
    ):
        if not os.path.exists(p):
            continue
        m = re.search(r'TOKEN\s*=\s*"([^"]+)"', open(p, encoding="utf-8").read())
        if m:
            return m.group(1)
    raise SystemExit("未找到 SIF 密钥：设置环境变量 SIF_TOKEN，或写入 %s/.token"
                     % SKILL_ROOT)


TOKEN = None

# 令牌桶：实测稳定吞吐 40~60 次/分钟，按 3.5 次/秒跑
_last_calls: list[float] = []
RATE = 3.5


def _throttle() -> None:
    now = time.monotonic()
    while _last_calls and now - _last_calls[0] > 1.0:
        _last_calls.pop(0)
    if len(_last_calls) >= int(RATE):
        time.sleep(max(0.0, 1.0 - (now - _last_calls[0])) + random.uniform(0, 0.05))
    _last_calls.append(time.monotonic())


def _ledger(rec: dict) -> None:
    try:
        os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
        with open(LEDGER, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass


# ---------------------------------------------------------------- http

def _once(url: str, data: bytes | None) -> dict:
    req = urllib.request.Request(
        url, data=data, method="POST" if data else "GET",
        headers={"authorization": "Bearer " + TOKEN,
                 "content-type": "application/json;charset=UTF-8"})
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.loads(r.read().decode("utf-8"))


def call(site: str, path: str, body: dict | None = None, params: dict | None = None,
         retries: int = 4) -> dict:
    """调用一次接口，返回原始响应（含 code / data / consumedQuota / remainQuota）。"""
    global TOKEN
    if TOKEN is None:
        TOKEN = load_token()

    site = site.upper()
    if site not in SUPPORTED:
        raise SystemExit("%s 不在 SIF 支持站点内（支持 %s）" % (site, "/".join(SUPPORTED)))

    q = dict(params or {})
    q.setdefault("country", site)
    url = (BASE % site) + path + "?" + urllib.parse.urlencode(q)
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None

    last_err = None
    for attempt in range(retries):
        _throttle()
        started = time.time()
        try:
            resp = _once(url, data)
        except urllib.error.HTTPError as e:
            snippet = ""
            try:
                snippet = e.read().decode("utf-8", "replace")[:200]
            except Exception:  # noqa: BLE001
                pass
            last_err = "HTTP %s %s" % (e.code, snippet)
            if e.code in (401, 403):
                break
            time.sleep(min(8.0, 1.5 * (attempt + 1)) + random.uniform(0, 1))
            continue
        except Exception as e:  # noqa: BLE001
            last_err = "%s: %s" % (type(e).__name__, e)
            time.sleep(min(8.0, 1.5 * (attempt + 1)) + random.uniform(0, 1))
            continue

        code = resp.get("code")
        _ledger({"ts": datetime.now(CST).isoformat(timespec="seconds"),
                 "site": site, "path": path, "elapsed_ms": int((time.time() - started) * 1000),
                 "code": code, "consumedQuota": resp.get("consumedQuota"),
                 "remainQuota": resp.get("remainQuota"), "msg": resp.get("message"),
                 "ok": code == 1})

        if code == 1:
            return resp
        if code == -22:                       # 访问过于频繁
            time.sleep(min(8.0, 3.0 + attempt * 1.5) + random.uniform(0, 1))
            last_err = "code=-22 访问过于频繁"
            continue
        if code == -20:
            raise SystemExit("配额已用完（code=-20）")
        if code == -25:
            raise SystemExit("该 key 未分配配额（code=-25）")
        raise RuntimeError("%s %s 返回 code=%s: %s" % (site, path, code, resp.get("message")))

    raise RuntimeError("%s %s 重试用尽: %s" % (site, path, last_err))


# ---------------------------------------------------------------- 0 点自检

def get_quota() -> dict:
    return call("US", "getActiveQuotaList")


def get_ready(site: str, granularity: str = "last_7d") -> dict:
    return call(site, "getSifLastDataTime", params={"country": site, "granularity": granularity})


def _fmt_quota(resp: dict) -> str:
    rows = resp.get("data") or []
    if isinstance(rows, dict):
        rows = [rows]
    today = datetime.now(CST).date()
    out = ["  %-12s %-12s %12s %12s %12s" % ("周期起", "周期止", "额度", "已用", "剩余")]
    for r in rows:
        try:
            start = datetime.strptime(str(r.get("periodStart")), "%Y-%m-%d").date()
            end = datetime.strptime(str(r.get("periodEnd")), "%Y-%m-%d").date()
        except (TypeError, ValueError):
            out.append("  " + json.dumps(r, ensure_ascii=False))
            continue
        limit_, used = r.get("quotaLimit") or 0, r.get("usedCount") or 0
        out.append("  %-12s %-12s %12s %12s %12s %s"
                   % (start, end, format(limit_, ","), format(used, ","),
                      format(limit_ - used, ","), "← 生效中" if start <= today <= end else ""))
    return "\n".join(out)


def _fmt_ready(data: dict) -> str:
    if not isinstance(data, dict):
        return "  " + json.dumps(data, ensure_ascii=False)[:400]
    lines = ["  %s (%s) 下次刷新 %s 分钟" % (data.get("countryName", "-"),
                                        data.get("timeZone", "-"),
                                        data.get("nextTickMinutes", "-")),
             "  %-3s %-22s %-18s %-11s %-11s" % ("", "模块", "moduleCode", "数据日期", "窗口")]
    for r in data.get("list") or []:
        mark = "OK" if r.get("dataReady") is True else ("NO" if r.get("dataReady") is False else "--")
        lines.append("  %-3s %-22s %-18s %-11s %s~%s" % (
            mark, str(r.get("name", ""))[:22], str(r.get("moduleCode", ""))[:18],
            r.get("dataTime") or "-", r.get("startTime") or "-", r.get("endTime") or "-"))
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="SIF 客户端 / 0 点自检")
    ap.add_argument("--check", nargs="*", metavar="SITE", help="查站点就绪状态（0 点）")
    ap.add_argument("--quota", action="store_true", help="只查配额（0 点）")
    ap.add_argument("--granularity", default="last_7d")
    ap.add_argument("--call", nargs=2, metavar=("SITE", "PATH"), help="直接调一次接口")
    ap.add_argument("--body", help="--call 时的 JSON 请求体")
    args = ap.parse_args()

    if args.call:
        body = json.loads(args.body) if args.body else None
        r = call(args.call[0], args.call[1], body=body)
        print(json.dumps(r, ensure_ascii=False, indent=2)[:4000])
        return 0

    if not (args.check is not None or args.quota):
        ap.print_help()
        return 0

    print("== getActiveQuotaList（0 点）==")
    q = get_quota()
    print("code=%s" % q.get("code"))
    print(_fmt_quota(q))

    for site in (args.check or []):
        site = site.upper()
        print("\n== getSifLastDataTime %s（0 点）==" % site)
        try:
            r = get_ready(site, args.granularity)
        except Exception as e:  # noqa: BLE001
            print("  失败：%s" % e)
            continue
        print(_fmt_ready(r.get("data")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
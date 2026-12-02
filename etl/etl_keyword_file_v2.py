# -*- coding: utf-8 -*-
"""导入「原ASIN关键词表」：拆成 词维表 / 词日指标 / ASIN级反查 三张表。"""
import re
import sys
from collections import Counter
from datetime import date, datetime

import openpyxl
import pymysql

sys.stdout.reconfigure(encoding="utf-8")

F = r"C:\Users\lyh\Documents\ChatGPT\AI关键词词库搭建\原ASIN关键词表_20261110.xlsx"
TODAY = date(2026, 11, 10)
NOW = datetime.now()
SITE = {"amazon.co.uk": "UK", "amazon.com": "US", "amazon.de": "DE",
        "amazon.fr": "FR", "amazon.it": "IT", "amazon.es": "ES", "amazon.ca": "CA", "amazon.co.jp": "JP"}
CUR = {"UK": "GBP", "US": "USD", "DE": "EUR", "FR": "EUR", "IT": "EUR", "ES": "EUR", "CA": "CAD", "JP": "JPY"}


def num(v):
    if v is None:
        return None
    s = str(v).strip().replace(",", "").replace("%", "")
    if s in ("", "None", "-", "—"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def as_int(v):
    f = num(v)
    return int(f) if f is not None else None


wb = openpyxl.load_workbook(F, data_only=True, read_only=True)
ws = wb["ASIN关键词"]
it = ws.iter_rows(values_only=True)
hdr = next(it)
IDX = {h: i for i, h in enumerate(hdr) if h}

kw_level, asin_level = {}, {}
issues = Counter()
for r in it:
    site = (r[IDX["站点"]] or "").strip()
    asin = (r[IDX["ASIN"]] or "").strip()
    kw = (r[IDX["关键词"]] or "").strip()
    if not (site and asin and kw):
        issues["缺字段"] += 1
        continue
    mk = SITE.get(site)
    if not mk:
        issues["未知站点:" + site] += 1
        continue
    kw = re.sub(r"[\ufeff\u200b\u200c\u00a0]", "", kw).strip()
    cn = r[IDX["关键词翻译"]]

    # 词级指标（同站点同词同一天只存一份）
    kw_level[(mk, kw)] = [
        mk, kw, TODAY, cn, CUR.get(mk),
        as_int(r[IDX["月搜索量"]]), as_int(r[IDX["ABA周排名"]]),
        as_int(r[IDX["月购买量"]]), num(r[IDX["购买率"]]),
        as_int(r[IDX["展示量"]]), as_int(r[IDX["点击量"]]),
        as_int(r[IDX["商品数"]]), num(r[IDX["PPC竞价"]]),
        "keyword_file", 1,
    ]

    # ASIN 级
    asin_level[(mk, asin, kw)] = [
        mk, asin, kw, TODAY, NOW,
        num(r[IDX["流量占比"]]), as_int(r[IDX["预估周曝光量"]]),
        (r[IDX["流量词类型"]] or None),
        1 if "主要" in str(r[IDX["流量词类型"]] or "") else 0,
        None, None, None, None, None,
    ]
wb.close()

print("词级:", len(kw_level), "| ASIN 级:", len(asin_level), "| 跳过:", dict(issues))

conn = pymysql.connect(host="172.16.11.27", user="root", password = os.environ.get("PASSWORD", ""),
                       database="amazonAdvt", charset="utf8mb4", autocommit=False)
cur = conn.cursor()

# 1) keyword 表只装 MCP 反查，本文件不写

# 2) 词日指标
cur.executemany(
    "INSERT INTO keyword_metrics (marketplace, keyword, stat_date, keyword_cn, currency, "
    "monthly_search_volume, aba_week_rank, purchase_count, purchase_rate, impressions, clicks, "
    "product_count, ppc_bid_suggested, data_source, batch_id) "
    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE "
    "monthly_search_volume=COALESCE(VALUES(monthly_search_volume), monthly_search_volume),"
    "aba_week_rank=COALESCE(VALUES(aba_week_rank), aba_week_rank),"
    "purchase_count=COALESCE(VALUES(purchase_count), purchase_count),"
    "purchase_rate=COALESCE(VALUES(purchase_rate), purchase_rate),"
    "impressions=COALESCE(VALUES(impressions), impressions),"
    "clicks=COALESCE(VALUES(clicks), clicks),"
    "product_count=COALESCE(VALUES(product_count), product_count),"
    "ppc_bid_suggested=COALESCE(VALUES(ppc_bid_suggested), ppc_bid_suggested)",
    list(kw_level.values()))

# 3) ASIN 级反查
cur.executemany(
    "INSERT INTO keyword_reverse (marketplace, asin, keyword, fetched_date, captured_at, traffic_share, "
    "traffic_count, keyword_type, main_traffic_flag, traffic_distribution, organic_rank, organic_rank_pos, "
    "ad_rank, ad_rank_pos) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE "
    "traffic_share=COALESCE(VALUES(traffic_share), traffic_share),"
    "traffic_count=COALESCE(VALUES(traffic_count), traffic_count),"
    "keyword_type=COALESCE(VALUES(keyword_type), keyword_type),"
    "main_traffic_flag=GREATEST(main_traffic_flag, VALUES(main_traffic_flag))",
    list(asin_level.values()))

conn.commit()
for t in ("keyword", "keyword_metrics", "keyword_reverse"):
    cur.execute("SELECT COUNT(*) FROM `%s`" % t)
    print("  %-16s %d 行" % (t, cur.fetchone()[0]))
conn.close()
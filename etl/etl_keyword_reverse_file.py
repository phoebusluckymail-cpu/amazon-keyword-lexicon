# -*- coding: utf-8 -*-
"""导入「原ASIN关键词表」到 keyword_reverse（多站点合并，冲突则新值覆盖非空）。"""
import json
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

rows = {}
issues = Counter()
for r in it:
    site = (r[IDX["站点"]] or "").strip()
    asin = (r[IDX["ASIN"]] or "").strip()
    kw = (r[IDX["关键词"]] or "").strip()
    if not (site and asin and kw):
        issues["缺站点/ASIN/关键词"] += 1
        continue
    mk = SITE.get(site)
    if not mk:
        issues["未知站点:" + site] += 1
        continue
    key = (mk, asin, kw)
    if key in rows:
        issues["文件内重复"] += 1
        continue
    rows[key] = [
        mk, asin, kw,
        (r[IDX["关键词翻译"]] or None),
        num(r[IDX["流量占比"]]),
        (r[IDX["流量词类型"]] or None),
        1 if "主要" in str(r[IDX["流量词类型"]] or "") else 0,
        None,  # 来源文件名不写进 traffic_distribution（语义不符）
        as_int(r[IDX["预估周曝光量"]]),
        as_int(r[IDX["月搜索量"]]),
        as_int(r[IDX["月购买量"]]),
        num(r[IDX["购买率"]]),
        as_int(r[IDX["展示量"]]),
        as_int(r[IDX["点击量"]]),
        as_int(r[IDX["ABA周排名"]]),
        as_int(r[IDX["商品数"]]),
        num(r[IDX["PPC竞价"]]),
        TODAY, CUR.get(mk), NOW,
    ]
wb.close()

print("解析行:", len(rows), "| 跳过:", dict(issues))

conn = pymysql.connect(host="172.16.11.27", user="root", password = os.environ.get("PASSWORD", ""),
                       database="amazonAdvt", charset="utf8mb4", autocommit=False)
cur = conn.cursor()
cur.execute("INSERT INTO etl_batch (batch_type, source_file, started_at, status, operator, note) "
            "VALUES (%s,%s,%s,%s,%s,%s)",
            ("xlsx_import", "原ASIN关键词表_20261110.xlsx", NOW, "running", "etl", "keyword_reverse 多站点合并"))
batch = cur.lastrowid

cur.execute("SELECT COUNT(*) FROM keyword_reverse")
before = cur.fetchone()[0]

SQL = ("INSERT INTO keyword_reverse (marketplace, asin, keyword, keyword_cn, traffic_share, keyword_type, "
       "main_traffic_flag, traffic_distribution, traffic_count, monthly_search_volume, purchase_count, purchase_rate, "
       "impressions, clicks, aba_week_rank, product_count, ppc_bid_suggested, fetched_date, currency, captured_at) "
       "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
       "ON DUPLICATE KEY UPDATE "
       "keyword_cn=COALESCE(VALUES(keyword_cn), keyword_cn),"
       "traffic_share=COALESCE(VALUES(traffic_share), traffic_share),"
       "keyword_type=COALESCE(VALUES(keyword_type), keyword_type),"
       "main_traffic_flag=GREATEST(main_traffic_flag, VALUES(main_traffic_flag)),"
       "traffic_count=COALESCE(VALUES(traffic_count), traffic_count),"
       "monthly_search_volume=COALESCE(VALUES(monthly_search_volume), monthly_search_volume),"
       "purchase_count=COALESCE(VALUES(purchase_count), purchase_count),"
       "purchase_rate=COALESCE(VALUES(purchase_rate), purchase_rate),"
       "impressions=COALESCE(VALUES(impressions), impressions),"
       "clicks=COALESCE(VALUES(clicks), clicks),"
       "aba_week_rank=COALESCE(VALUES(aba_week_rank), aba_week_rank),"
       "product_count=COALESCE(VALUES(product_count), product_count),"
       "ppc_bid_suggested=COALESCE(VALUES(ppc_bid_suggested), ppc_bid_suggested)")

data = [list(v) for v in rows.values()]
for i in range(0, len(data), 500):
    try:
        cur.executemany(SQL, data[i:i + 500])
    except Exception as e:
        print("INSERT ERROR @", i, ":", str(e)[:300])
        bad = data[i]
        for j, v in enumerate(bad):
            print("   ", j, repr(v)[:80])
        raise
conn.commit()

cur.execute("SELECT COUNT(*) FROM keyword_reverse")
after = cur.fetchone()[0]
cur.execute("SELECT marketplace, COUNT(*) FROM keyword_reverse GROUP BY marketplace")
dist = dict(cur.fetchall())
cur.execute("UPDATE etl_batch SET status='success', finished_at=%s, rows_total=%s, rows_ok=%s, note=%s WHERE id=%s",
            (NOW, len(data), len(data), "keyword_reverse 合并导入（新值覆盖非空）", batch))
conn.commit()

print("导入前:", before, "| 导入后:", after, "| 新增:", after - before)
print("站点分布:", dist)
print("批次:", batch)
conn.close()
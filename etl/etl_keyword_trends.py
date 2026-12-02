"""补关键词侧的空列：PPC 竞价、ABA 集中度、月度搜索趋势、排名趋势。

周口径换算（源 → 库）：
    PPC(周) 周五  → +2 天 = 库里的周日
    ABA(周) 周六  → +1 天 = 库里周日
    搜索趋势(按周) 周截止日（周五） → +2 天

只 UPDATE 已有行（18 个词的唯一键都存在）。
搜索量(search_volume) 周表不动 —— 库里是 SIF 口径，约为源文件 1.5 倍，需业务确认后再覆盖。
"""
from __future__ import annotations

import sys

import pandas as pd

sys.path.insert(0, r"C:\Users\lyh\Documents\ChatGPT\AI运营\中间文件")
from db import connect  # noqa: E402

P = r"C:\Users\lyh\Documents\ChatGPT\AI运营\30ASIN_完整数据_20261110.xlsx"
APPLY = "--apply" in sys.argv


def nz(v):
    if v is None:
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return None if x != x else x


def weekly_period(series, offset_days):
    d = pd.to_datetime(series.astype(str).str.replace("-", ""), format="%Y%m%d", errors="coerce")
    return (d + pd.Timedelta(days=offset_days)).dt.strftime("%Y-%m-%d")


def monthly_period(series):
    d = pd.to_datetime(series.astype(str).str[:7] + "-01", errors="coerce")
    return d.dt.strftime("%Y-%m-%d")


def main() -> int:
    with connect() as c:
        cur = c.cursor()
        plan = []

        # ---------- 1) PPC 周 ----------
        pp = pd.read_excel(P, sheet_name="PPC竞价(周)")
        pp["kw"] = pp["关键词"].astype(str)
        pp["p"] = weekly_period(pp["期"], 2)
        pp["sug"], pp["lo"], pp["hi"] = (pd.to_numeric(pp[c_], errors="coerce")
                                         for c_ in ("建议竞价", "最低", "最高"))
        pp = pp.drop_duplicates(["kw", "p"])
        cur.execute("SELECT COUNT(*) FROM ai_keyword_trend_weekly WHERE ppc_bid_suggested IS NOT NULL")
        before_ppc = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM ai_keyword_trend_weekly WHERE click_share IS NOT NULL")
        before_aba = cur.fetchone()[0]
        print("PPC(周)：源 %d 条唯一(词,周)，库里 ppc 非空 %d 条" % (len(pp), before_ppc))
        plan.append(("ppc_w", pp))

        # ---------- 2) PPC 月 ----------
        pm = pd.read_excel(P, sheet_name="PPC竞价(月)")
        pm["kw"] = pm["关键词"].astype(str)
        pm["p"] = monthly_period(pm["期"])
        pm["sug"], pm["lo"], pm["hi"] = (pd.to_numeric(pm[c_], errors="coerce")
                                         for c_ in ("建议竞价", "最低", "最高"))
        pm = pm.drop_duplicates(["kw", "p"])
        print("PPC(月)：源 %d 条唯一(词,月)" % len(pm))
        plan.append(("ppc_m", pm))

        # ---------- 3) ABA 集中度 周 ----------
        ab = pd.read_excel(P, sheet_name="ABA集中度(周)")
        ab["kw"] = ab["关键词"].astype(str)
        ab["p"] = weekly_period(ab["周"], 1)
        ab["cs"] = pd.to_numeric(ab["点击总占比%"], errors="coerce")
        ab["cv"] = pd.to_numeric(ab["转化总占比%"], errors="coerce")
        ab = ab.drop_duplicates(["kw", "p"])
        print("ABA(周)：源 %d 条唯一(词,周)" % len(ab))
        plan.append(("aba", ab))

        # ---------- 4) 搜索趋势 月 ----------
        sm = pd.read_excel(P, sheet_name="搜索趋势(按月)")
        sm["kw"] = sm["关键词"].astype(str)
        sm["p"] = monthly_period(sm["月份"])
        for c_, k_ in [("搜索量", "sv"), ("ABA排名", "ar"), ("购买量", "pv"),
                       ("点击率", "ctr"), ("环比", "mom"), ("同比", "yoy")]:
            sm[k_] = pd.to_numeric(sm[c_], errors="coerce")
        sm = sm.drop_duplicates(["kw", "p"])
        print("搜索趋势(月)：源 %d 条唯一(词,月)" % len(sm))
        plan.append(("trend_m", sm))

        # ---------- 5) 排名趋势 ----------
        rk = pd.read_excel(P, sheet_name="排名趋势")
        rk["asin"] = rk["ASIN"].astype(str)
        rk["kw"] = rk["关键词"].astype(str)
        rk["d"] = pd.to_datetime(rk["日期"].astype(str), errors="coerce").dt.strftime("%Y-%m-%d")
        rk["og"] = pd.to_numeric(rk["自然位"], errors="coerce")
        rk["ad"] = pd.to_numeric(rk["广告位"], errors="coerce")
        rk = rk.dropna(subset=["d"]).drop_duplicates(["asin", "kw", "d"])
        print("排名趋势：源 %d 条唯一(ASIN,词,日)" % len(rk))
        plan.append(("rank", rk))

        if not APPLY:
            print("\n[预演] 未写库。")
            return 0

        # ---------- 执行 ----------
        n = {}

        rows = [(nz(r.sug), nz(r.lo), nz(r.hi), r.kw, r.p) for r in pp.itertuples()]
        cur.executemany("UPDATE ai_keyword_trend_weekly SET ppc_bid_suggested=%s, ppc_bid_min=%s, "
                        "ppc_bid_max=%s WHERE keyword=%s AND period_start=%s", rows)
        n["PPC周"] = cur.rowcount

        rows = [(nz(r.sug), nz(r.lo), nz(r.hi), r.kw, r.p) for r in pm.itertuples()]
        cur.executemany("UPDATE ai_keyword_trend_monthly SET ppc_bid_suggested=%s, ppc_bid_min=%s, "
                        "ppc_bid_max=%s WHERE keyword=%s AND period_start=%s", rows)
        n["PPC月"] = cur.rowcount

        rows = [(nz(r.cs), nz(r.cv), r.kw, r.p) for r in ab.itertuples()]
        cur.executemany("UPDATE ai_keyword_trend_weekly SET click_share=%s, conversion_share=%s "
                        "WHERE keyword=%s AND period_start=%s", rows)
        n["ABA周"] = cur.rowcount

        rows = [(nz(r.sv), nz(r.ar), nz(r.pv), nz(r.ctr), nz(r.mom), nz(r.yoy), r.kw, r.p)
                for r in sm.itertuples()]
        cur.executemany("UPDATE ai_keyword_trend_monthly SET search_volume=%s, aba_rank=%s, "
                        "purchase_volume=%s, ctr=%s, mom=%s, yoy=%s "
                        "WHERE keyword=%s AND period_start=%s", rows)
        n["搜索月"] = cur.rowcount

        rows = [(nz(r.og), nz(r.ad), r.asin, r.kw, r.d) for r in rk.itertuples()]
        cur.executemany("UPDATE ai_keyword_rank_daily SET organic_rank=%s, ad_rank=%s "
                        "WHERE asin=%s AND keyword=%s AND stat_date=%s", rows)
        n["排名"] = cur.rowcount

        c.commit()
        print("\n已提交:", n)

        for t, col in [("ai_keyword_trend_weekly", "ppc_bid_suggested"),
                       ("ai_keyword_trend_weekly", "click_share"),
                       ("ai_keyword_trend_monthly", "search_volume")]:
            cur.execute("SELECT COUNT(*), SUM(%s IS NOT NULL) FROM %s" % (col, t))
            print("  复核 %s.%s: 总 %s / 非空 %s" % (t, col, *cur.fetchone()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
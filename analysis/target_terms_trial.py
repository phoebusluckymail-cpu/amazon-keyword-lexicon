"""Keyword discovery and conditional click-share scenarios; no display-rank mapping."""
import json, math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/目标自然流量词_2026-10-20'
OUT.mkdir(exist_ok=True)
# Observed on DE SellerSprite keyword-conversion page, latest week 41 (10/04-10/10).
# These are tool values, not independently audited Amazon actuals or our CVR.
rows = [
 ('schreibtischunterlage','大词',226219,53499,24740,846,[.1407,.0812,.0523]),
 ('mauspad xxl','大词',35752,12691,3876,314,[.1471,.1297,.0551]),
 ('schreibtisch unterlage','中词',13760,2462,1260,39,[.1186,.0924,.0786]),
 ('schreibtisch unterlegmatte','中词',6188,991,476,16,[.1313,.1197,.0618]),
 ('tastatur unterlage','中词',3810,603,234,8,[.0875,.0813,.0500]),
 ('excel schreibtischunterlage deutsch','功能精准词',2741,282,240,15,[.4783,.1196,.0652]),
 ('schreibtischunterlage excel deutsch','低量功能词',645,83,70,3,[.4138,.1379,.1379]),
]
benchmarks = [
 ('B0EXAMPLE6','excel schreibtischunterlage deutsch',3,'第1页, 3 / 21','2026-10-20 16:24'),
 ('B0EXAMPLE3','excel schreibtischunterlage deutsch',2,'第1页, 2 / 21','2026-10-20 16:24'),
 ('B0EXAMPLE3','tastatur unterlage',10,'第1页, 10 / 65','2026-10-20 07:46'),
 ('B0EXAMPLE3','schreibtisch unterlage',74,'第2页, 4 / 62','2026-10-15'),
 ('B0EXAMPLE3','schreibtischunterlage excel deutsch',10,'第1页, 10 / 25','2026-10-16'),
 ('B0EXAMPLE11','schreibtisch unterlegmatte',26,'第1页, 26 / 58','2026-10-20 01:03'),
 ('B0EXAMPLE11','mauspad xxl',58,'第3页, 19 / 22','2026-10-20 10:24'),
 ('B0EXAMPLE11','schreibtisch unterlage',71,'第2页, 6 / 70','2026-10-20 05:49'),
 ('B0EXAMPLE11','mousepad xxl',60,'第3页, 20 / 28','2026-10-20 10:24'),
 ('B0EXAMPLE11','desk mat',50,'第1页, 50 / 56','2026-10-15'),
 ('B0EXAMPLE7','schreibtischunterlage',159,'第3页, 47 / 56','2026-10-03'),
 ('B0EXAMPLE7','excel schreibtischunterlage deutsch',8,'第1页, 8 / 21','2026-10-20 16:24'),
]

def fit(top):
    remaining=1-sum(top); n=10000
    def tail(a):
        return top[2]*3**a*(sum(r**(-a) for r in range(4,n+1))+n**(1-a)/(a-1)-.5*n**(-a)+a/12*n**(-a-1))
    lo,hi=1.0001,10.
    while tail(hi)>remaining:hi*=2
    for _ in range(60):
        a=(lo+hi)/2
        if tail(a)>remaining:lo=a
        else:hi=a
    a=(lo+hi)/2
    assert abs(sum(top)+tail(a)-1)<1e-9
    return a

result=[]
for term,tier,month,s,c,b,top in rows:
    a=fit(top)
    def share(r):return top[r-1] if r<=3 else top[2]*(r/3)**(-a)
    assert all(share(r)>=share(r+1)>0 for r in range(1,1000))
    result.append(dict(term=term,tier=tier,monthly_search_estimate=month,weekly_searches=s,weekly_clicks=c,weekly_purchases=b,market_click_purchase_ratio=b/c,top3_click_shares=top,alpha=a,
        scenarios=[dict(click_rank=r,click_share=share(r),monthly_purchases_at_market_cvr=b*30/7*share(r),monthly_units_if_one_per_purchase=b*30/7*share(r),half_market_cvr_units=b*30/7*share(r)*.5) for r in [3,5,10,20,50]],
        not_actual_natural_sales=True,monthly_search_period='2026-09 reference / monthly reverse metric',weekly_period='2026 W41 10/04-10/10; ABA share subperiod not independently confirmed'))

longtail=[('schreibtischunterlage excel',49,34,1),('mauspad excel',40,29,1),('mousepad excel shortcuts deutsch',40,39,3),('shortcuts unterlage deutsch',36,19,1),('mauspad excel shortcuts deutsch',36,31,1),('excel mauspad',36,24,1),('excel shortcuts unterlage deutsch',31,25,2),('mousepad excel',29,21,1),('excel mauspad deutsch',28,23,2),('exel mauspad deutsch',24,20,1),('mauspad mit tastenkombinationen',22,9,1)]
data=dict(captured_at='2026-10-20',market='DE',own_asin='B0EXAMPLE1',status='candidate_discovery_and_conditional_market_scenarios_only',tiers='本样本相对分层：月搜索>=20000大词，2000至19999中词，<2000低量；语义精准/长尾另列，不按字数判断规模',
    source='https://www.sellersprite.com/v3/keyword-conversion-rate',results=result,
    benchmarks=[dict(asin=x[0],term=x[1],natural_rank=x[2],page_raw=x[3],rank_date=x[4],source='https://www.sellersprite.com/v3/keyword-reverse/?q='+x[0]+'&marketId=4&date=&badges=') for x in benchmarks],
    longtail_observed=[dict(term=t,weekly_searches=s,weekly_clicks=c,weekly_purchases=b,top3_click_shares=None) for t,s,c,b in longtail],
    coverage={'reverse_asins_refreshed':4,'reverse_rows_visible':[17,20,20,20],'prior_discovery_rows':177,'prior_unique_terms':84,'permission_limits':'BSTOT35仅20行，其余扩展样本亦有权限缺口；未绕过'},
    excluded=['schreibtischunterlage rosa:颜色不符','schreibtischunterlage zum beschreiben:可书写用途不符','excel:软件等混合意图','formula词:印刷功能待核','huucozn:竞品品牌','tastenmeister:品牌/特定设计身份待核'],
    caveats=['自然展示位不能套成点击量排序','周总量与ABA份额可能不同样本/窗口，不保证严格同分母','点击和购买可能含广告及其他商品，非目标ASIN自然成交','按市场CVR推我方为情景；宽泛词尤其可能高估','购买次数非件数，演示假设每次1件','月搜索为另一自然月估算，不与周购买直接混算','跨词不得简单加成去重销量','缺值不当零；3点不足识别真实尾部','SPR非增长时间；未识别跨词推动系数或达位速度'])
(OUT/'取数与情景结果.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
lines=['# 目标自然流量词：首次采集与销量情景','', '2026-10-20，DE，B0EXAMPLE1。已刷新4款竞品反查及6组转化率查询；低量功能词随精准词组返回。未投广告。','',
'## 词库与可观察自然位置','', '|层级/用途|搜索词|月搜索估算|对标自然位（字段日期见JSON）|','|---|---|---:|---|']
for d in result:
    bm='；'.join(f"{x[0]} 第{x[2]}位" for x in benchmarks if x[1]==d['term']) or '待补'
    lines.append(f"|{d['tier']}|{d['term']}|{d['monthly_search_estimate']:,}|{bm}|")
lines+=['','大/中词阈值只是本样本工作分层，不是平台标准；低量词不自动等于语义长尾。XXL尺寸购买意图须对照80×30cm，泛词样本不代表同规格需求。EKOLE头词自然159位为10/03记录，未称10/20实时自然位；其他字段时间分开保存。','',
'## 在不同点击竞争水平下的月销量情景','', '公式：周点击×30/7×点击份额×市场点击购买率；等于周购买×30/7×份额。仅假设每次购买1件，整月稳定且我方达到市场CVR；非自然销量承诺。前三保持实际份额，其后按现有幂律尾部。','', '|搜索词|周购买工具值|点击第3名|点击第10名|点击第20名|','|---|---:|---:|---:|---:|']
for d in result:
    v={x['click_rank']:x['monthly_units_if_one_per_purchase'] for x in d['scenarios']}
    lines.append(f"|{d['term']}|{d['weekly_purchases']}|{v[3]:.2f}|{v[10]:.2f}|{v[20]:.2f}|")
lines+=['', '上述各列为互斥情景，不能相加；若我方CVR仅市场一半，结果减半，这只是敏感性而非置信区间。工具的周量与ABA份额分母/期间未独立证明一致，不能据数值校验通过声称准确。','',
'**不能将BSTOT自然第10位代入点击第10名。** 本轮发现目标自然位，但未获取这些对标在同词下的真实点击份额或位置CTR。所以上表完成的是潜力情景，尚未完成“达到对标自然位→我方自然销量”的可验证映射。低量长尾多数缺前三份额，暂不借用大词曲线；11条有周购买的长尾原值已存JSON，缺购买值不记零。','',
'## 长尾→中词→大词的时间','', '目前不能可靠给出天数；即使知道某位置能卖多少，也不能得出到该位置要多少天。SPR为工具估计维持首页所需8天订单量，不是积累SPR单就能上首页，也不是跨词传递公式。','',
'需要补：投放前及后续同词自然位置序列、该词/长尾广告实际成交与预算、基线自然销量、竞争及需求变化、跨词带动的实测证据。首次先建立时间序列，再按实际变化做区间更新；转入中/大词以需求、购买理由、经济性及小额验证结果为条件，不要求按字数逐级解锁。长尾有效并不保证核心词能进前排。','',
'下一步由Codex补对标同词点击份额/购买份额（如可获得）、时间序列可用性及我方CVR，再校准本模型。当前没有预算或线上投放授权，不以新增情景改变原经济准入判断。','',
'## 证据与口径','', '来源为已登录内置浏览器正常可见结果；反查最近30天，周转化工具显示更新至2026第41周10/04—10/10，月搜索背景为既有9月指标。读取固定关键词列与指标列按行数对齐；4款返回17/20/20/20行。本轮最新ASIN词数及排名不覆盖旧快照。','',
'复用口径台账SS04/07/08/10/15和关键词转化率功能限定；反查曝光/点击SS09待核，虽页面读到但未用于计算。工具转化率、ABA份额和购买量不当ERP实绩。查到的搜索词不是完整市场。详见取数与情景结果.json。']
(OUT/'目标词与计算结论.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps([{'term':d['term'],'alpha':round(d['alpha'],5),'q3':round(d['scenarios'][0]['monthly_units_if_one_per_purchase'],2),'q10':round(d['scenarios'][2]['monthly_units_if_one_per_purchase'],2),'q20':round(d['scenarios'][3]['monthly_units_if_one_per_purchase'],2)} for d in result],ensure_ascii=False))

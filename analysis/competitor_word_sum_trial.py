"""Frozen rank-offset sensitivity; does not fit the target total sales."""
from pathlib import Path
from urllib.parse import unquote
import json, re, math, statistics, csv
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs/竞品逐词销量回算_2026-10-20'
OUT.mkdir(exist_ok=True)
raw=json.loads((ROOT/'outputs/竞品销量模型核验_2026-10-20/FASBET反查详细行.json').read_text(encoding='utf-8'))

def number(s):
    s=s.splitlines()[0].replace(',','').strip()
    return float(s) if re.fullmatch(r'\d+(\.\d+)?',s) else None

def tail(a,p3):
    # Euler-Maclaurin remainder after 200 terms; alpha>1.
    n=200
    return p3*3**a*(sum(r**(-a) for r in range(4,n+1))+n**(1-a)/(a-1)
        -.5*n**(-a)+a/12*n**(-a-1)-a*(a+1)*(a+2)/720*n**(-a-3))

def fit(p):
    assert p[0]>=p[1]>=p[2]>0 and sum(p)<1
    lo=1.000001;hi=5
    while tail(hi,p[2])>1-sum(p):hi*=2
    for _ in range(65):
        mid=(lo+hi)/2
        if tail(mid,p[2])>1-sum(p):lo=mid
        else:hi=mid
    a=(lo+hi)/2
    assert abs(sum(p)+tail(a,p[2])-1)<1e-9
    return a

def share(p,a,r):
    # Fractional rank is an explicit interpolation, not an observed rank.
    def one(n):return p[n-1] if n<=3 else p[2]*(n/3)**(-a)
    n=math.floor(r);f=r-n
    return one(n)*(1-f)+one(n+1)*f

rows=[]
for item in raw['rows']:
    c=item['cells'];p=[float(x)/100 for x in re.findall(r'点击:\s*([\d.]+)%',item['text'])[:3]]
    row=dict(term=unquote(item['links'][0].split('k=')[1]),natural_rank=number(c[5]),rank_raw=c[5],
        monthly_search=number(c[9]),monthly_purchases=number(c[12]),top3=p if len(p)==3 else None,
        traffic_type=c[3],ad_rank_raw=c[6],source='FASBET反查详细行.json')
    row['alpha']=fit(p) if len(p)==3 else None
    rows.append(row)
assert len(rows)==50 and len({r['term'] for r in rows})==50
# Small-word donors selected without the target product's total sales.
donors=[r for r in rows if r['monthly_search'] is not None and r['monthly_search']<=2000 and r['monthly_purchases'] is not None and r['top3']]
donor_b=sorted(r['monthly_purchases'] for r in donors)
template=[statistics.median(r['top3'][i] for r in donors) for i in range(3)]
template_a=fit(template)
def quantile(xs,q):
    x=(len(xs)-1)*q;n=int(x);f=x-n
    return xs[n]*(1-f)+xs[min(n+1,len(xs)-1)]*f
missing_b_estimate=statistics.median(donor_b)
summary=[]
for offset in [0,2,4,6]:
    direct=imputed=no_rank=0
    for r in rows:
        p=r['top3'] or template;a=r['alpha'] or template_a
        b=r['monthly_purchases'] if r['monthly_purchases'] is not None else missing_b_estimate
        # Non-returned natural ranks are left unknown, not changed to zero.
        q=b*share(p,a,r['natural_rank']+offset) if r['natural_rank'] is not None else None
        r[f'monthly_units_offset_{offset}']=q
        if q is None:no_rank+=1
        elif r['monthly_purchases'] is None:imputed+=q
        else:direct+=q
    total=direct+imputed
    summary.append(dict(raw_ads_assumption=8,ad_fraction=offset/8,rank_offset=offset,
        directly_calculable_units=direct,missing_purchase_imputed_units=imputed,subtotal=total,
        unranked_terms=no_rank,tool_single_variant_sales_estimate=291,
        subtotal_to_tool_ratio=total/291,subtotal_gap=total-291,
        gap_rate=total/291-1,not_full_sales_error=True))

# Hide the share vector of each small word; estimate it from the OTHER small words.
heldout=[]
for r in donors:
    if r['natural_rank'] is None:continue
    others=[x for x in donors if x is not r]
    p=[statistics.median(x['top3'][i] for x in others) for i in range(3)];a=fit(p)
    reference=r['monthly_purchases']*share(r['top3'],r['alpha'],r['natural_rank']+4)
    predicted=r['monthly_purchases']*share(p,a,r['natural_rank']+4)
    heldout.append(dict(term=r['term'],curve_reference_units=reference,hidden_shares_prediction_units=predicted,
        absolute_error=abs(predicted-reference)))
heldout_summary=dict(count=len(heldout),curve_reference_sum=sum(x['curve_reference_units'] for x in heldout),
    imputed_sum=sum(x['hidden_shares_prediction_units'] for x in heldout),
    WAPE=sum(x['absolute_error'] for x in heldout)/sum(x['curve_reference_units'] for x in heldout),
    meaning='检验份额补值对完整曲线算例的重现，不是真实销量验证')
result=dict(asin='B0EXAMPLE12',market='DE',captured_at='2026-10-20',coverage=[50,76],
    status='conditional_keyword_subtotal_vs_tool_total_not_validated',units_per_purchase_assumption=1,relative_cvr_assumption=1,
    period='反查月度购买工具值；最近30天排名快照；非严格同期历史回放',
    donor_terms=[r['term'] for r in donors],missing_b_median=missing_b_estimate,
    missing_b_q25_q75=[quantile(donor_b,.25),quantile(donor_b,.75)],
    pooled_small_top3=template,pooled_small_alpha=template_a,
    summary=summary,rows=rows,small_word_hidden_share_trial=heldout,small_word_hidden_share_summary=heldout_summary)
(OUT/'逐词计算与参数.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
fields=['term','monthly_search','monthly_purchases','natural_rank','rank_raw','traffic_type','ad_rank_raw','alpha']+[f'monthly_units_offset_{i}' for i in [0,2,4,6]]
with (OUT/'逐词月销量.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
base=next(s for s in summary if s['rank_offset']==4)
direct=[r for r in rows if r['monthly_units_offset_4'] is not None and r['monthly_purchases'] is not None]
missing=[r for r in rows if r['monthly_units_offset_4'] is not None and r['monthly_purchases'] is None]
unranked=[r for r in rows if r['natural_rank'] is None]
lines=['# FASBET逐词月销量回算与工具月销对照','',
 '2026-10-20，DE B0EXAMPLE12，单变体。卖家精灵最近30天销量(父)估算291，变体1；因此可作为全商品估算参照，不是真实后台订单。结果没有用291反调参数。','',
 '## 固定算法及输入','',
 '按用户要求试用：有效点击名次≈自然排名＋前置广告位数×折算比例。前置8个为研究假设，非逐词实数；折算25%/50%/75%，分别后移2/4/6位，不把全部广告位相加。该近似不是平台已证实的排名映射。','',
 '单词月件数情景＝该词月购买工具值B×幂律点击份额p(r)×相对市场CVR系数k×每次购买件数u。此次k=1、u=1为固定演示假设；前三原值保留，第4名起以尾部守恒求alpha；不截断。月购买量、搜索量来自本次反查月度字段，不再用周购买×30/7填同一列；排名为不同日期快照、ABA份额为最近一周，仍非严格同期回测。','',
 '这是一个简化的购买量法B×p；只有商品CVR等于市场平均值才对应点击量法。不能据此称已取得商品真实转化率或自然增量。','',
 '## 覆盖与缺值','',
 'FASBET返回76词，本轮已保存50词；补取下一页未成功返回新行，后续页面连接异常，未将重复的50行当第二页。47词有自然排名、3词排名未返回。47词中44词有月购买量，3词购买量缺失。未采26词及未返回排名3词的贡献均未知，未当零；下述合计是可算部分小计，不冒称完整76词预测。','',
 '全部已采50词均有前三点击份额，因此该样本无需给点击份额强行补值。为回答小词无比例的问题，另做遮挡实验见下文。','',
 '## 逐词结果（基准：8个前置广告×50%→后移4位）','',
 '|词|月购买工具值|自然位|近似点击名次|月销量情景|',
 '|---|---:|---:|---:|---:|']
for r in sorted(direct,key=lambda x:x['monthly_units_offset_4'],reverse=True):
    lines.append(f"|{r['term']}|{r['monthly_purchases']:g}|{r['natural_rank']:g}|{r['natural_rank']+4:g}|{r['monthly_units_offset_4']:.4f}|")
lines += ['',f"44词直接计算小计：**{base['directly_calculable_units']:.4f}件/月**。按不同关键词成交互斥的情景直接累加，不再额外乘70%等任意去重折扣；市场工具的跨词归因仍未独立证明互斥。",'',
 '## 缺购买量的小词组','',
 f"3词缺搜索/月购买量，不能仅靠幂律补齐需求。此次临时以已知月搜索≤2000的{len(donors)}词为供体，取月购买量中位数{missing_b_estimate:g}次/词，四分位范围{quantile(donor_b,.25):g}—{quantile(donor_b,.75):g}；各词仍用自身前三份额和自然位。这只是小词组敏感性，不证明这些缺值词真的每月有6次购买。",'',
 '|缺值词|自然位|月购买暂估|月销量情景|','|---|---:|---:|---:|']
for r in missing:lines.append(f"|{r['term']}|{r['natural_rank']:g}|{missing_b_estimate:g}|{r['monthly_units_offset_4']:.4f}|")
lines += ['',f"缺购买量词组暂估合计{base['missing_purchase_imputed_units']:.4f}件/月；按需求供体四分位替换6次，合计范围{base['missing_purchase_imputed_units']*quantile(donor_b,.25)/missing_b_estimate:.4f}—{base['missing_purchase_imputed_units']*quantile(donor_b,.75)/missing_b_estimate:.4f}。不是统计置信区间。",'',
 '缺自然位的3词：'+ '、'.join(r['term'] for r in unranked)+'。这些词月购买量分别为'+ '、'.join(str(r['monthly_purchases']) for r in unranked)+'，但没有本商品可代入的自然位，不输出伪精确销量。','',
 '## 累加与291件工具估算的对比','',
 '|广告位折算|44词直接小计|3词缺值暂估|可算部分合计|占291件|与291件差额|',
 '|---|---:|---:|---:|---:|---:|']
for s in summary:
    label='不修正对照' if s['rank_offset']==0 else f"8×{s['ad_fraction']:.0%}，后移{s['rank_offset']}位"
    lines.append(f"|{label}|{s['directly_calculable_units']:.2f}|{s['missing_purchase_imputed_units']:.2f}|{s['subtotal']:.2f}|{s['subtotal_to_tool_ratio']:.2%}|{s['subtotal_gap']:.2f}|")
lines += ['',
 '基准小计19.38相当于工具全商品291的6.66%，差271.62；这是“已覆盖关键词小计对全商品估算”的缺口，不是完整预测实测误差93.34%。即使取消广告修正，小计也仅34.87。调小广告折算比例不能单独让本次已有词计算重现291，但缺词/缺排名/其他入口/时间变化及商品CVR都可能解释部分差额，不能将差额直接归罪幂律尾部。','',
 '## 无点击比例的小词：遮挡试算','',
 f"对{len(heldout)}个已知小词逐个隐藏其前三点击份额，使用其他小词的前三份额逐项中位数，再按同一幂律算法求尾部，保留被预测词自身购买量及排名；没有使用291调参。完整曲线原参考合计{heldout_summary['curve_reference_sum']:.4f}件，遮挡补值合计{heldout_summary['imputed_sum']:.4f}件；对完整曲线参考的加权绝对差{heldout_summary['WAPE']:.2%}。",'',
 '该结果仅说明同类份额补值在这组曲线算例中改动不大，不能称小词真实销量预测准确率95%。这些“参考销量”也由同一个未验收模型产生，缺乏真实词内成交标签。供体按规模挑选，语义/集中度分层还需更多样本；不可把本批模板固化为所有小词标准。','',
 '## 核验判断','',
 '1. 已完成逐词、缺值小词组、累加和工具月销对照；公式守恒校验通过，44词与3词暂估分列。','2. 按用户指定的近似排名方法和市场平均CVR，本批可算部分远低于工具全商品月销；暂不能验收为可用的总销量预测。','3. 单词真实准确性未验收：只有排名/份额与工具购买量，没有同期间商品词内真实成交标签。前三回填不是尾部独立验证。','4. 多词累计未机械扣重；但词覆盖、归因互斥及广告/关联推荐入口仍需补齐，不能将广告销量再无条件加到混合份额预测上。','5. 下一步先补剩余26词与3个无排名词入口，并核同月历史份额/CVR；再在另一独立单变体上验证。暂不修改原广告预算或发布“模型预测通过”。','',
 '证据：outputs/竞品销量模型核验_2026-10-20/FASBET反查详细行.json、竞品销量页面原始行.json；本目录逐词月销量.csv与逐词计算与参数.json。当前平台只读操作，无广告上线。']
(OUT/'逐词核验报告.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps(dict(summary=summary,small_word_donors=len(donors),missing_b=missing_b_estimate,
    heldout=heldout_summary,top=sorted([r for r in rows if r['monthly_units_offset_4'] is not None],key=lambda r:r['monthly_units_offset_4'],reverse=True)[:8]),ensure_ascii=False,indent=2))

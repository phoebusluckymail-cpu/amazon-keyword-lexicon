"""Explicit planning assumptions, not fitted competitor growth or causal forecasts."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs/目标自然流量词_2026-10-20'
src=json.loads((OUT/'取数与情景结果.json').read_text(encoding='utf-8'))
terms={r['term']:r for r in src['results']}
groups={
 '功能词':['excel schreibtischunterlage deutsch','schreibtischunterlage excel deutsch'],
 '中词':['schreibtisch unterlage','schreibtisch unterlegmatte','tastatur unterlage'],
 '大词':['schreibtischunterlage','mauspad xxl']}
# Explicit chosen planning checkpoints. NOT empirically estimated quantiles.
configs={
 '乐观':dict(days=[30,60,90],ranks=[5,10,20],cvr_factor=1.0),
 '对标':dict(days=[60,90,180],ranks=[10,20,50],cvr_factor=.5),
 '悲观':dict(days=[90,180,None],ranks=[20,50,None],cvr_factor=.25)}

def q(term,rank,factor):
 r=terms[term]
 p=r['top3_click_shares'][rank-1] if rank<=3 else r['top3_click_shares'][2]*(rank/3)**(-r['alpha'])
 return r['weekly_purchases']*30/7*p*factor

res={}
for name,c in configs.items():
 active=[];stage=[]
 for i,(group,names) in enumerate(groups.items()):
  rank=c['ranks'][i]; day=c['days'][i]
  if rank is not None:active += [dict(term=t,group=group,click_rank_assumption=rank,units=q(t,rank,c['cvr_factor'])) for t in names]
  vals=[x['units'] for x in active]
  stage.append(dict(stage=group,cumulative_day_assumption=day,stage_reached_assumption=day is not None,active_term_count=len(active),
   monthly_gross_sum=sum(vals),monthly_overlap_unknown_lower=max(vals),
   contributions=[dict(x) for x in active],
   note='max-to-sum is overlap extreme bound, not confidence interval; missing groups not counted as zero'))
 res[name]=dict(config=c,stages=stage)
out=dict(status='illustrative_planning_assumptions_not_market_average_or_budget_basis',date='2026-10-20',market='DE',asin='B0EXAMPLE1',
 evidence_anchor='先前两核心词曲线只覆盖约90天；Huucozn多数20-60位、右端约3位；BSTOT起始已接近前排。不能识别从广告起投至中大词阶段的周期。',
 assumptions='时间点、份额名次及我方CVR折减均为规划参数，不是竞品统计估计；对标仅情景名称，不称已拟合近条件竞品中位数。无排名达位保证。',
 natural_condition='仅在假设模型中这些点击/成交全部经自然入口获得时，可解释为自然目标量；原市场输入含混合入口，现实广告/自然拆分未知，不能自动计成广告带动自然增量。',
 coverage='7个有模型输入的词；另11条长尾有购买数据但无点击份额，另列而不借曲线；原84词发现库未全部收录或具备量化输入。',
 scenarios=res,
 unmodeled_longtail=src['longtail_observed'],
 longtail_weekly_gross=sum(x['weekly_purchases'] for x in src['longtail_observed']),
 longtail_weekly_max=max(x['weekly_purchases'] for x in src['longtail_observed']),
 notes=['功能词、中词、大词可以同时发展，模型保留已获得词贡献，未按阶段清零','收录不等于自然曝光或成交，未收录数量不得乘平均单量','极端重叠max与不重叠sum只给条件范围，不虚设去重率','未达大词保留未达，不将未知写0','一购买一件、周量外推30天，未扣退货','阶段目标月水平不当整月已达到；未计算月内爬坡累计销量','无新竞品历史曲线或因果验证，不因本表放宽旧经济边界'])
(OUT/'多词周期与销量情景.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
lines=['# 多词自然流量：周期与销量条件情景','', '2026-10-20，DE，B0EXAMPLE1。当前权限不足；按用户要求先用已有数据形成可计算的三档规划。**时间是人为选定的规划节点，不是市场平均、经验分位数或已拟合竞品周期。**','',
'## 周期假设（从未来测试开始计）','', '|情景|功能词/长尾验证|中词贡献形成|大词贡献形成|','|---|---:|---:|---:|',
'|乐观|30天|60天|90天|','|对标（基准规划）|60天|90天|180天|','|悲观|90天|180天|未假设可达到|','',
'约90天的旧曲线只提供短期波动及较慢改善的背景，不足以证明上述具体天数。选整月节点是为了与仓储、预算及清货期限联算；不能用此表声称市场通常需1/2/3个月。“对标”目前只是用户要求的情景名，未计算出可比竞品中位数。','',
'## 多词与销量算法','', '7词分为：功能词2个、中词3个、大词2个。初始功能词阶段不假装11个长尾已有足够输入；验证期实际广告销量另算。中词阶段继续保留功能词，大词阶段继续保留功能/中词；不要求前一阶段结束才能尝试后一阶段。','',
'份额目标分别取：乐观功能/中/大点击名次5/10/20；基准10/20/50；悲观20/50/未知。我方CVR分别假设市场的100%/50%/25%。所有均为敏感性参数，没有实证证明这些份额或CVR一定可达。每词月量=周购买工具值×30/7×该词幂律点击份额×CVR系数。','',
'**点击名次不是自然位置。** 表中量先称条件参考销量；只有额外假设这些份额全部由自然入口取得时才可当自然目标量。真实广告/自然比例、自然基线及增量未识别，不可把本表直接加到广告销量上。','',
'|情景|阶段|累计天数假设|累计模型词数|月参考量重叠极限范围|','|---|---|---:|---:|---:|']
for n,d in res.items():
 for x in d['stages']:
  day=str(x['cumulative_day_assumption']) if x['cumulative_day_assumption'] is not None else '未知/未假设达标'
  lines.append(f"|{n}|{x['stage']}|{day}|{x['active_term_count']}|{x['monthly_overlap_unknown_lower']:.2f}—{x['monthly_gross_sum']:.2f}|")
lines+=['', '区间下端取活跃词预测量最大值、上端取其总和，代表完全重叠/完全不重叠两端；不是统计置信区间，也不是已核实自然销量。跨词购买/顾客可能重复，不能固定打一个去重折扣。悲观末行只保留已建模功能/中词，不表示大词销量等于零。','',
'## 更多长尾和收录','',
f"另外11条有周购买值的功能长尾，工具周购买原值合计{out['longtail_weekly_gross']}次、最大单词{out['longtail_weekly_max']}次；仅为市场混合需求背景，不能当我方销量或直接追加。它们缺前三点击份额/我方承接参数，继续保留在机会池。",'',
'原竞品反查84个去重词是发现词库，不是我方已收录84词。已知我方插件仅返回3自然词（非完整到店词），不称全部流量来自1词。后续按词建立收录/可见/有点击/有成交四层，长尾、相关词和大词可同时进入；新增数据后按词补算，禁止“收录词数×每词平均销量”。','',
'## 使用和复查','',
'当前数据不支持广告经济准入结论翻转；本表用于看自然增长假设需要多强才有空间。每阶段评估实际入口、成交和广告成本后再更新参数；达标天数未知时允许持续未达，不自动延长期限。样本小不把很快/慢样本自动剔除；后续权限恢复再以真实竞品周期替换上述人工天数。没有进行线上广告、改价或补货。', '',
'来源：取数与情景结果.json（4款竞品反查、6组周转化查询）；关键词历史排名入口实测.md；三档竞品周期_权限与统计口径.md。程序work/multiword_cycle_scenarios.py。']
(OUT/'多词周期与销量预估.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
for n,d in res.items():
 for s in d['stages']:
  assert s['monthly_gross_sum']>=s['monthly_overlap_unknown_lower']>=0
  assert len(s['contributions'])==s['active_term_count']
print(json.dumps({n:[{k:s[k] for k in ['stage','cumulative_day_assumption','active_term_count','monthly_overlap_unknown_lower','monthly_gross_sum']} for s in d['stages']] for n,d in res.items()},ensure_ascii=False))

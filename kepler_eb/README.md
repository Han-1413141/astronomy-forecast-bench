# Kepler 指定时点后的首次主食 1.0.0

实测来源留出共 513 题，每个 KIC 只留一场。向答题者提供早期主食历元、周期、预报起算日和将要开始观测的时刻，要求报出开测后的第一次主食中心，不提供轨次。判定首次的依据是开测前后连续的两次真实主食。两次测时合成一个判断，只有后一次是得分目标。

## 资料边界

Kepler 处于绕日轨道。题面时刻统一为 BJD_TDB 减 2400000.0，注意零点没有再减半天。截止为 56300.0，开测为 56344.0，相隔 44 日。两组输入、测时均取同一平台的原始研究。

| 家族 | 预报日已知输入 | 后测 |
|---|---|---|
| Conroy | [Slawson 等 2011，Q0–2 目录](https://doi.org/10.1088/0004-6256/142/5/160)，VizieR J/AJ/142/160/table3 的 BJD 和 Per | [Conroy 等 2014，表 1](https://doi.org/10.1088/0004-6256/147/2/45)，J/AJ/147/45/table1，取 Type=1 |
| Gies | [Gies 等 2012，表 1](https://doi.org/10.1088/0004-6256/143/6/137)，J/AJ/143/137/table1 的主食行 T0 和 P | [Gies 等 2015，表 2](https://doi.org/10.1088/0004-6256/150/6/178)，J/AJ/150/178/table2 中 Type=1 的 TE |

原始期刊日期分别为 2011-10-12、2012-05-02，CDS 后来的数据库上线日期不用于推定预报日。早期 Q0–2 论文说明[历元取自当时的 MAST 实际时间列](https://arxiv.org/pdf/1103.1659#page=9)，[2011 年团队网页](https://keplerebs.villanova.edu/v2)有版本和示例。按 [Kepler 时标勘误](https://archive.stsci.edu/kepler/timing_error.html) 页面 2012-11-29 的说明，闰秒前的旧数据统一加 66.184 秒。Gies [方法第 2 节](https://arxiv.org/pdf/1510.01950#page=3)也区分前次的 UTC 与新表的 TDB。后测在 [Q16](https://archive.stsci.edu/missions-and-data/kepler/field)，[任务公告 22，第 6 至 7 页](https://archive.stsci.edu/kepler/release_notes/release_notes22/DataRelease_22_20130802.pdf#page=6)明确该季产品已用 TDB。原 FITS 片段实核 TIMESYS、BJDREFI、TIMEDEL、KEPLERID 与 QUARTER。

Conroy 的[方法第 2.3 节](https://arxiv.org/pdf/1306.0512#page=4)和[研究组文件说明 etv 条](https://keplerebs.villanova.edu/about)区分名义 BJD 和观测减计算偏差。该表名义时刻加 ETV 秒数除 86400 才得到测时。团队网页举例使用日，VizieR 本表 ETV 的列单位为秒。用 56220–56248 的独立时段核对同星同食，27 颗星有 441 对。与 Gies 后测相比，加上偏差的绝对差中位数为 45.96 秒，直接用名义值为 105.24 秒，减去偏差为 209.61 秒。这些配对只验证字段解释，不是新试题或第二份独立观测。

## 选择与分歧

- 两组后期星表计 1,284 个不同 KIC。2011 年表有 2,177 行，含重复和多编号条目。按逐行记录核对，不将论文题名中的总数当成可用行数。保留能唯一匹配、已分类且已知历元的 687 个旧表目标和 Gies 的 41 个系统。共同目标优先用后者。
- 以 [Kirk 等 2016](https://doi.org/10.3847/0004-6256/151/3/68) 后表复核多历元、主次食身份、周期倍数和反射变化。以 [Coughlin 等表 2](https://cdsarc.cds.unistra.fr/viz-bin/cat/J/AJ/147/119) 查混淆源。后期资料只用于证据核查和筛选。与已有 531 个凌星或食双星宿主按编号和位置对照，最小角距 58.12 角秒。新卷内 5 对 120 角秒以内近邻的周期不同，见 [统计](private/counts.json)。
- 向前后取最近主食，中心测时不确定度各限 150 秒。相邻性的核对、边界和时标条件见[选择标准](../research/kepler_eb_protocol.md)。共核对 Conroy 2,170 行、Gies 1,103 行。仅保留能确认相邻主食的观测机会，不能把缺失观测作阴性。来源校核看过部分数据，不声称前瞻注册。
- 原偏差出现 40 个 −1439.770 秒与 64 个 +1319.760 秒，恰在字段标明的极值。部分星连续多次完全相同。23 个系统因依赖这样的数值被单列，包含 7 个同时会因误差门槛被剔除的系统。KIC 9851944 两次与另一论文相差约 6.8 分钟，也碰到端点，按论文分歧单独排除。上述计数按首个排除理由去重。
- [排除表（完整包）](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip)共 771 个系统。入选系统中 25 个有另一论文的同次高精度对照，共 50 次，对照相差中位数 0.634 分钟，最大 2.856 分钟。另从 [Kepler Mission Data](https://registry.opendata.aws/mast-kepler/) 取 15 个产品的 30 个局部字节片段。12 个入选系统在原通量与校正通量均显示下降。两个端点样本局部最低处分别偏离约 103、114 分钟。冲突星局部覆盖不足。29.4 分钟长曝光片段用于交叉检查，保留发表的拟合测时作为真值。

## 实际程序结果

固定主指标为误差不超过 5 分钟。只收最终中心时刻，不给轨次推导或工具调用过程分。各家族按全分母计，弃答不命中。

| 程序与家族 | 数量 | 1 分钟 | 5 分钟 | 10 分钟 | 30 分钟 | 60 分钟 | 绝对误差中位数 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 线性外推 Conroy | 478 | 13 | 60 | 118 | 270 | 379 | 25.19 分钟 |
| 线性外推 Gies | 35 | 17 | 27 | 28 | 33 | 35 | 1.25 分钟 |
| 开测后半周期 Conroy | 478 | 0 | 0 | 4 | 34 | 83 | 184.34 分钟 |
| 开测后半周期 Gies | 35 | 0 | 0 | 0 | 0 | 0 | 707.30 分钟 |

[线性程序](runs/v10/science/summary.json)按旧历元加整数倍周期求开测之后第一项。[固定半周期](runs/v10/coin/summary.json)只保留周期信息。[全弃答](runs/v10/abstain/summary.json)作答率和命中率均为 0。

去掉观测边界前后 5 分钟内的案例，两组分别为 59/469、26/34。将真值整体前移或后移 67.184 秒，Conroy 命中数在 60 至 63 间，Gies 在 25 至 27 间。仅考虑周期刊载末位的半个单位，经多个周期累积后，两组对应时间尺度中位数分别为 2.263 分钟、0.000364 分钟。这只是精度敏感性，早期基线长度、接触类型和选星条件也不同。Conroy 中 24 题偏差超过半个早期周期，提示跨周选择也会影响结果。所有实测在同一季度，集中于 6 个质心历日，不能按 513 个独立观测日解释。

## 使用和复核

在项目根执行。常规评分从 [盲题](blind/questions.jsonl.gz) 与 [私有答案（完整包）](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip) 分别读入。按每行的说明返回一个带原 id 和数值 mid 的 JSON 对象，或只填 id 和 abstain=true。

```powershell
python bench.py export --track kepler_eb --split holdout --seed 411 --out blind/kepler_eb_411.jsonl.gz
python bench.py baseline --method science --questions kepler_eb/blind/questions.jsonl.gz --run kepler_eb/runs/local01
python bench.py score --questions kepler_eb/blind/questions.jsonl.gz --answers incoming/kepler.jsonl --raw-dir incoming/kepler_raw --run kepler_eb/runs/import01
python -m research.registry verify --suite kepler_eb
python -m research.kepler_review
```

[40 件原件的索引](private/sources.jsonl.gz)列出定位、访问时间及内容摘要。更多查阅的网上出版物见上文，查阅日为 2026-12-13。整篇 PDF 未下载，保留出版物版本和页码。缺件按 `python -m research.registry restore --suite kepler_eb` 取回。[片段索引（完整包）](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip)单列字节范围、产品 ID、版本、访问时间、SHA-256 与许可。例 `python -m research.kepler_segments --restore-kic 9851944` 仅取相应缺件。可用 `python -m research.kepler_eb` 从星表、片段及既有卷宿主目录按冻结摘要重建。[复核结果](private/review.json)包含 1,026 个前后测时、独立窄窗查询、三个程序的 1,539 条轨迹及逐项灵敏度。

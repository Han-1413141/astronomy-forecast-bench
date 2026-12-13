# 食双星主食测光回放 1.0.0

82 个不同系统各取一次实测中心时刻。回答者在给定的历史起算日为 TESS 安排第 N 次主食观测，直接报出该次主食的中心时刻。题目指定轨次并以确有测时为条件，仅测定时能力。原论文选择了适合研究食时变化的系统，结果不外推到一般双星。

## 起算与真值

- 只给出 [Prša 等，ApJS 258, 16](https://doi.org/10.3847/1538-4365/ac324a) 的初版主食历元、周期和不确定度。星表 [J/ApJS/258/16](https://cdsarc.cds.unistra.fr/viz-bin/cat/J/ApJS/258/16) 的 152 个对应目标均在 2021 年 9 月 16 日更新，期刊版发表于 2022 年 1 月。统一的资料截止时刻为 BJD_TDB 2459630.0，约对应 2022 年 2 月 19 日。只选至少 30 天后发生的事件。TESS 是空间观测平台，时间已归算至太阳系质心。
- 真值为 [Esmer 和 Daylan，AJ 170, 322](https://doi.org/10.3847/1538-3881/ae0f9e) 的逐次主食时刻。逐题保留 [C1 表](https://cdsarc.cds.unistra.fr/viz-bin/cat/J/AJ/170/322) 原行及两侧误差。题面用 BTJD，即 BJD_TDB − 2457000。C1 的最晚受理扇区依照[原文第 2.2 至 2.4 节](https://arxiv.org/pdf/2503.20900#page=3)取 80。表 A2 仅核对早表，表 C2 两种测光的广义高斯拟合只作对照。其列说明有 TBD 字样，且拟合共用光变，不另计真值和独立样本。精确计时以 C1 的 TDB 及原仪器表头为准。
- 按各系统截止前已有的至多三个早期主食核对编号，允许整数周平移。编号只是指定目标的相对序号。未用后期周期、拟合残差、测时误差和扇区号提示答案。早期参考时刻不因核对而改动。2 个入选系统存在整数周平移。
- 观测时段比对 [MIT 运行时段](https://tess.mit.edu/public/files/TESS_FFI_observation_times.csv)、[MAST 观测档案](https://mast.stsci.edu/portal/Mashup/Clients/Mast/Portal.html) 和 [TESS 公开测光产品](https://registry.opendata.aws/mast-tess/)。实际两分钟产品必须与目标匹配，不能只凭全幅曝光时间推断。时标与采样质量字段见 [MAST 数据产品说明](https://outerspace.stsci.edu/spaces/TESS/pages/14563420/2.0%2B-%2BData%2BProduct%2BOverview)。只用质量标志为零的有效点判定局部食形。详见[建卷记录](../research/binary_protocol.md)。

## 样本取舍和复核

初始 152 个 TIC。复核 376 条早期记录，1,564 条后续 C1 与 6,621 条后续 C2。早期星表与 NASA Exoplanet Archive 中主卷 245 个 KIC 及 204 个 TIC 逐对核对方位，入选系统最近也相隔 517.77 角秒。按 [SIMBAD 的 V1143 Cyg 交叉索引](https://simbad.harvard.edu/simbad/sim-id?Ident=V%2A+V1143+Cyg) 合并重名条目。另将几乎同相同周期、相隔约 96 角秒的两颗邻星视为一组，保留初版周期不确定度较小的一颗，避免孔径污染重复计数。

| 排除理由 | 系统数 |
|---|---:|
| 同一星体或可能同一信号 | 2 |
| 轨次近半周歧义 | 1 |
| 无窗口内 C1，含只有 C2 的 2 个系统 | 24 |
| 未通过时段、测时误差及两分钟产品要求 | 19 |
| 只有未通过实测点复核的单一拟合 | 9 |
| 高精度拟合互差超过 5 分钟 | 15 |

对 18 个起初只有主拟合且存在两分钟产品的系统逐个检查局部实测。15 份在中心附近没有无标记有效点，2 份覆盖不足，1 份两列都出现明显下降。按固定顺序，6 个系统在后续获得合格对照，另 2 个后续存在拟合冲突。全部 15 个争议项和每隔十个抽取的 9 个成对系统也查了局部测光。9 份抽查均在两列出现明显下降。共读取 42 次光变的 84 个字节片段、10,122 个二进制表行。局部最低处受平底食、噪声与采样影响，不能充当精确中点。

入选 81 个有同次 SAP、PDCSAP 辅助拟合的系统，合计 162 个辅助测时，与主测时相距中位数 0.666 分钟，最大 3.709 分钟。另 1 个单一拟合通过实测点复核。总共 23 个扇区、75 个按 BJD 取界的历日。独立单位按去重系统计，共用设备和处理方法仍会引入相关性。

## 答卷和结果

只将 [盲题](blind/questions.jsonl.gz) 中的一条交给受试端。输出 `{"id":"原题号","mid":数值}`，或 `{"id":"原题号","abstain":true}`。评分只看最终中心时刻，5 分钟边界计命中。分母包括弃答。

| 实际运行程序 | 1 分钟 | 5 分钟 | 10 分钟 | 30 分钟 | 60 分钟 | 绝对误差中位数 |
|---|---:|---:|---:|---:|---:|---:|
| [初版历元加整周](runs/v10/science/summary.json) | 14 | 31 | 41 | 51 | 64 | 11.19 分钟 |
| [将上述日内小数固定为 0.5](runs/v10/coin/summary.json) | 2 | 2 | 4 | 6 | 6 | 388.81 分钟 |
| [一律弃答](runs/v10/abstain/summary.json) | 0 | 0 | 0 | 0 | 0 | 无作答 |

全 82 个系统的线性外推有 31 个命中，均值绝对误差 44.34 分钟，第 90 百分位 107.07 分钟。只看双拟合为 31/81，保留原先首个选择的为 28/76。对各扇区等权平均命中率 42.82%，每次去掉一个扇区后整体命中率范围为 35.90% 至 40.00%。这些是程序预测的真实误差。局部片段按论文时刻定位，仅用于复核，从未传给程序。

## 复现

项目根运行。日常出卷和评分只需 Python 标准库。联网取回缺件使用 requests。

```powershell
python bench.py export --track binary --split test --seed 312 --out blind/binary_312.jsonl.gz
python bench.py baseline --method science --questions binary/blind/questions.jsonl.gz --run binary/runs/new_science
python bench.py score --questions binary/blind/questions.jsonl.gz --answers incoming/binary.jsonl --raw-dir incoming/binary_raw --run binary/runs/new_import
python -m research.registry verify --suite binary
python -m research.binary_review
```

[来源清单](private/sources.jsonl.gz) 有 46 件校验通过的原件及各自的许可、时间和 URL，完整原件限本地。缺件可 `python -m research.registry restore --suite binary`。另需主档案的 nasa_ps.csv 及主卷凌星宿主清单作排重。[片段清单（完整包）](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip) 记录实际产品名称、日期、Range、ETag、SHA-256 与判据，可用 `python -m research.binary_review --restore-tic 167692429` 按 TIC 只取回缺失的相同版本片段。服务器若不接受部分读取就停止。备齐后可执行 `python -m research.binary` 依冻结摘要重建。[标准答案（完整包）](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip)、[排除记录（完整包）](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip)、[复核结果](private/review.json) 和 [分层统计](private/counts.json) 为评测侧私有文件。

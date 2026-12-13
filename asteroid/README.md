# 小行星掩星观测预报 1.0.0

给定一场候选掩星的世界日、小行星编号、历史轨道要素、背景星位置及自行，以及观测队提供的台站与设备条件，请列出实际记录到掩星的站点。答题只需 `id` 和 `seen_sites`。全未见填空数组，放弃整题用 `abstain=true`。站号不分顺序，重复、越界、额外字段均不合规。

## 规模与观察单位

[盲卷](blind/questions.jsonl.gz) 和 [真值（完整包）](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip) 均为 gzip 压缩的 UTF-8 JSONL。每行独立。时间范围为 1998-09-22 至 2018-12-30，1,862 颗不同小行星、1,862 个不同背景目标、1,406 个世界日。完整卷是单独来源留出。站次只用于分层诊断，不能当成 4,226 个独立事件。

| 入题台站的结局 | 场次 |
|---|---:|
| 全部明确未见 | 1,531 |
| 至少一站看见且至少一站未见 | 236 |
| 所有站均见 | 95 |

原件来自 [Frappa, E. – Euraster – 2023](https://euraster.ericfrappa.com/results/)。感谢各报告人及资料整理者。查阅的逐年文件中共分出 8,130 个事件块，3,137 个通过初筛。每个小行星先保留合格站点较多的一场，平局用日期、编号与星号的固定散列排序。剔除 1,254 个同一小行星的其他场次、18 个与 0.6 主卷月掩星目标重叠的场次、3 个重复背景目标。去重使用 J2000 附近的 10 角秒阈值。同场同名报告人和取至 0.01° 后的同站只取一份，同站相反报告不计。456 个报告人署名散列和 606 个取整站址也有跨日重复。

## 什么算一次实际观测

只取同一个世界日内有起止时刻、观测时长 30 至 7,200 秒、有 WGS84 水平基准、口径、方法和明确结果的报告。O+ 要求消失与复现均落在观测窗口内，二者之差与报告时长相差不超过 0.25 秒。O− 必须为实填的否定报告。无记录、O?、归属有疑问的注记、预报行 P+ 均不作阴性。完整逐场取舍在 [排除表（完整包）](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip)，站级筛选原因在 [统计](private/counts.json)。

信息截止于机会前七天的 00:00 UT。题内站址、设备和计划观测日是由实到记录重建的条件，未声称这些排班单曾于七天前公开。报告人、观测起止、消失和复现时刻、天气、报告注释及所有预报线只供核对。实测问题是条件式回放，地点选择及天气会影响结局。Euraster 从 2019 年起只发布至少一个阳性报告的事件。该段排除。更早的短时全阴性事件也可能未刊，此处的阳性比例仅描述入选观测机会。

## 星历证据与争议

[逐件目录](private/sources.jsonl.gz) 含 176 件，记录 URL、访问时间、SHA-256、许可及取回方法。每题的 event 指向年份文件、事件锚点和原始块散列。各站有原行序号及内容散列，orbit、star_ref 标明星表文件、物理行及原行散列。JPL 数值校核的 20 件原件见 [独立归档（完整包）](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip)，数据属性见 [SSD FAQ](https://ssd.jpl.nasa.gov/faq.html)。Euraster 报告、CDS 及 IRSA 表格留在本地供复核，按各来源许可引用。公开传播前应另核数据权限。

- [Batrakov 与 Shor 的 I/245 编目说明](https://cdsarc.cds.unistra.fr/viz-bin/ReadMe/I/245?format=html&tex=true) 的 Note (1) 指定 JD 2451000.5。实取表中 7,315 行的 Ep 字段显示 1998-06-02。使用说明规定的 1998-07-06，保留原字段。第 719 号特殊历元排除。10 个编号在两候选日期的 [JPL 平黄经差](../evidence/epoch_comparison.json) 支持该判定。轨道解的观测最迟到 1996 年。Note (6) 的 U 是轨道不确定性等级，0 为最高精度，缺值保留为空。
- 背景星使用原版 [Hipparcos 和 Tycho](https://www.cosmos.esa.int/documents/532822/552851/vol1_all.pdf)、[Tycho-2](https://cdsarc.cds.unistra.fr/viz-bin/ReadMe/I/259?format=html&tex=true) 或 [PPM 北表](https://cdsarc.cds.unistra.fr/viz-bin/ReadMe/I/146?format=html&tex=true)。Tycho 第一版仅接受 [T49 说明](https://hipparcos-tools.cosmos.esa.int/pstex/sect2_02.pdf#page=20) 中已查无双星迹象的 Y。PPM 赤经自行由时间秒每年换成包含赤纬余弦的毫角秒每年。新旧星表以来源公布年代确定使用下限，实际采用日期保存在各题依据中。
- [UCAC2](https://arxiv.org/abs/astro-ph/0403060)、[UCAC3](https://cdsarc.cds.unistra.fr/viz-bin/ReadMe/I/315?format=html&tex=true)、[UCAC4](https://arxiv.org/abs/1212.6182)、[URAT1](https://aas.org/posts/news/2015/04/usno-releases-first-version-newest-star-catalog) 依次取 2003-08-01、2009-10-01、2012-12-01、2015-05-01 后可用。使用的 NASA/IPAC IRSA 数据为 Zacharias 等（2013）[UCAC4](https://doi.org/10.26131/IRSA17) 和 Zacharias 等（2015）[URAT1](https://doi.org/10.26131/IRSA19)。感谢 NASA/IPAC Infrared Science Archive。UCAC4 的 1,070 条跨库共有记录坐标和自行在预设精度内一致，另查到 66 条。两处都未查到的 514-152364 不改号。1,136 条中 74 条双星标志非零，筛去。见 [逐库检查](../evidence/ucac_check.json)。

## 本地基线

| 方法 | 整场名单全对 | 有阳性时名单全对 | 站次均衡准确率 | 作答覆盖 |
|---|---:|---:|---:|---:|
| 轨道积分 science | 1,517/1,862 | 8/331 | 51.28% | 100% |
| 全报未见 negative | 1,531/1,862 | 0/331 | 50.00% | 100% |
| 各站固定掷币 coin | 610/1,862 | 52/331 | 50.02% | 100% |
| 仅按纬度中位数 network | 350/1,862 | 46/331 | 44.78% | 49.89% |

主指标是整场名单严格相等。站次均衡准确率为全部阳性站的召回率和全部阴性站正确率的等权平均，弃答保留在分母。另报按日期和星表、按站址和报告人分组的结果。纬度基线假设东西向影带，按各站纬度中位数及估计半径选站，单站弃答。这仅检查地理排布中包含的线索。完整原始轨迹、逐题成绩和分层汇总见 [四次独立首试](runs/v10)。

轨道积分用 Encke 法和 4 天步长的四阶 Runge–Kutta，计入八大行星摄动、光行时、台站转动和恒星自行。采用 [CNEOS 的星等与直径关系](https://cneos.jpl.nasa.gov/tools/ast_size_est.html)，固定几何反照率 0.14。未拟合小行星轮廓、单颗反照率、站点天气和仪器失败。穿过地平的判断用地心站矢与目标方向的点积近似。10 颗星在固定的 2020-01-01 太阳中心坐标与 JPL 之差中位数约 2,167 千米，8 天和 4 天步长的差中位数约 123 千米。见 [积分检查](../evidence/orbit_control.json)。这些是三维位置误差，不能直接作地面影带误差。初试阳性站只命中 31/749，阴性站命中 3,422/3,477。相对全部报未见，整场净少 14 次命中。事后另按有无阳性各占一半计算完整名单正确率，轨道程序为 50.49%。[复核与配对差](private/review.json) 不增加样本。

## 复现

在项目根目录执行。评分程序和基础天文计算均可离线运行。原件恢复是额外的研究步骤。试次目录须为新目录。

```powershell
python -B bench.py export --track asteroid --split holdout --seed 97 --out local/asteroid97.jsonl.gz
python -B bench.py baseline --questions asteroid/blind/questions.jsonl.gz --method science --run asteroid/runs/replay01
python -B bench.py score --questions asteroid/blind/questions.jsonl.gz --answers local/responses.jsonl --run asteroid/runs/external01 --raw-dir local/trace
python -B -m research.registry verify --suite asteroid
python -B -m research.asteroid_review
```

已有全套题面和判分文件无需下载。研究复原另用 `python -B -m research.registry restore --suite asteroid`。CDS 服务若只改变时间戳，也会保留原始字节和数据区两种摘要的区别。恢复后确认原件，再执行 `python -B -m research.epoch`、`python -B -m research.ucac_check`、`python -B -m research.propagation` 与 `python -B -m research.asteroid`。完整重建须有原有的 0.6 主卷公开题面供背景星去重。原始记录无再分发依据时，只在私人研究目录取回。

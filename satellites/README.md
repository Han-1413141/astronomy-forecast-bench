# 木卫、土卫、天卫互掩互食测光卷 1.0.0

本卷有 **60 次事件，58 个 UTC 日，39 处代表站位，18 种无序卫星对**。1973-08-30 至 2021-08-30，互食 42 场，互掩 18 场。每题给定一次观测任务，要求从提前七天零时开始，预报当日哪一分钟最暗。日程、目标和实到台站作为已知条件。预报结果按实测光变判分。入选需获得可用光变，本卷只测计时。可见性和真实阴性另见主卷月牙、小行星掩星。

| 资料 | 复读曲线 | 过筛曲线 | 计分事件 | 主程序命中 | 另一套历表命中 |
|---|---:|---:|---:|---:|---:|
| [早期木卫](https://nsdb.imcce.fr/obsphe/obsphe-en/Jmu/phemu73-79-data/) | 23 | 4 | 2 | 2 | 2 |
| [PHESAT95](https://ftp.imcce.fr/pub/NSDC/saturn/raw_data/phenomena/mutual/1995/) | 65 | 26 | 15 | 12 | 12 |
| [PHEURA07](https://ftp.imcce.fr/pub/NSDC/uranus/raw_data/phenomena/mutual/2007/) | 36 | 17 | 12 | 11 | 9 |
| [PHESAT09](https://ftp.imcce.fr/pub/NSDC/saturn/raw_data/phenomena/mutual/2009/) | 32 | 16 | 12 | 10 | 11 |
| [巴西木卫](https://nsdb.imcce.fr/obsphe/obsphe-en/Jmu/phemu21cat-data/) | 8 | 4 | 3 | 2 | 2 |
| [2021 国际木卫](https://nsdb.imcce.fr/obsphe/obsphe-en/Jmu/phemu21-data/light-curves-points/) | 25 | 16 | 16 | 16 | 16 |
| 合计 | 189 | 83 | 60 | 53 | 52 |

本卷独立出卷，全部作测试。与主卷共享 IMCCE 资料体系，不能作为独立机构的来源留出。建卷核对了主卷 556 组木卫事件。同一天同一母行星、同种遮挡和有序卫星对只计一次。多站和多通道先检查所有合格测光极小值的跨度，超过两分钟整组退出，合格时择采样间隔中位数最短者，再按路径摘要打破平手。14 个多记录组中 7 组相同，7 组相差 60 秒。23 条旁证全部进私有证据。

## 预报和判分

以 UTC 自然分钟为界，先合并同时刻测点，再取各分钟实测相对通量的中位数。取惟一最低的合格分钟，以该分钟第 30 秒为标准时刻。绝对误差不超过 120 秒计 1，否则计 0。每题只返回含 id、utc 的 JSON，可以明确弃答。详见[题面](blind/questions.jsonl.gz)和[逐题证据（完整包）](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip)。各来源分列，给出答题覆盖率、计时误差、按天和站点等分组的表现。弃答留在全卷分母，误差中位数只看有效回答。

有效曲线至少 30 个不同采样时刻。每分钟至少 3 个不同测时，最低分钟及其两侧各两分钟均须合格。平移桶边界半分钟再分桶，极小相差至多一分钟。两肩各取前后 15% 的点，至少 4 点，归一化后，较暗一肩与极小的差至少 0.015，并达到合并两肩各自绝对偏差中位数的 2 × 1.4826 倍。极小距两端均至少 150 秒。只收太阳在地平下、母行星在地平上的记录。用已发表的测量解核对事件与采样区间，不用拟合列来替代光度值。此筛选偏向深、长、采样密集的事件。106 份未通过的原件见[排除表（完整包）](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip)。

- 早期木卫按表头地点及 UT 时间。对进入评分的分钟观测以 UT 近似 UTC。单秒以内的时标差异在分桶边界仍可能产生影响。
- 1995 年土卫取前三列时分秒和第四列差星等，按 10 的 −0.4 倍星等次幂转通量。三个站的 1995-07-22 3E2 文件从 23 时延续至 24 时，[同站实测解](https://ftp.imcce.fr/pub/NSDC/saturn/raw_data/phenomena/mutual/1995/astrom.htm)在 00:04 附近，故将 24 时归入表头当日。10 条合格记录的原坐标与论文站表相差超过 0.1°，保留原值，按站名及口径定位。
- 2008–09 年土卫用第 1 列 MJD(TT) 减 TT−UTC，通量取第 3 列。[USNO 时标表](https://maia.usno.navy.mil/ser7/tai-utc.dat)给出 TAI−UTC，另加 32.184 秒。2008 年差 65.184 秒，2009 年差 66.184 秒。31 个正常文本中第 2 列有 30 个符合 UTC，YUN 一件符合 TT，逐点比对。原库标注的低质量 dat 不采。
- 2007 年天卫和 2021 年国际木卫都取第一列 UTC 分钟和第二列实测光通量。天卫 8 月 14 日 TUG 的原时间没有覆盖[同站登记时刻](https://ftp.imcce.fr/pub/NSDC/uranus/raw_data/phenomena/mutual/2007/astrometric-positions.txt)，不移动采样点，同场另站单独审核。国际木卫核对[活动目录](https://nsdb.imcce.fr/obsphe/obsphe-en/Jmu/phemu21-astrom.htm)及[原刊表 2](https://academic.oup.com/view-large/374550301)。目录 85 件，25 件取得曲线。未提取的 60 件有 20 件属同场备用，22 件大于本轮 92 KiB 阈值，9 件有质量标记，8 件无唯一解，1 件缺唯一站址。[候选清单（完整包）](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip)中日期和代码即已覆盖的同场，不增加题数。
- 巴西木卫用第 2 列 UTC 秒与第 3 列实测通量。逐点核对 JD 及[论文表 4](https://arxiv.org/pdf/2310.00807#page=6)。两份文件名写 8 月 8 日，JD 和论文均指向 9 日。另两条 4 月记录没有覆盖正式解，退出。站表见[逐行转录（完整包）](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip)与[出版物和查阅位置（完整包）](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip)。三篇 A&A 论文经 DOI 和可访问的转录交叉定位，未取得三个原刊 PDF 的本地副本。

## 程序比较

木卫两程序共用几何预报。土卫采用 [1994 年已公布的 AT93 表](https://pds-rings.seti.org/rpx/tucson_1994/rpx_bdl/table5.dat)及 [TASS 或 D93](https://ftp.imcce.fr/pub/ephem/satel/phesat09/)，天卫采用 [LA06 或 GUST86](https://ftp.imcce.fr/pub/ephem/satel/pheura07/)。表格含未入卷日期，按已知行星、日期、次序、种类查找，时标换至 UTC。零条或多解即弃答。木卫程序为现代回算，土、天卫表格按活动前可获得的版本查值。两种评测条件需按来源分别解释。

| 本地程序 | 回答 | 30 秒内 | 60 秒内 | 120 秒内 | 有效答案绝对误差中位数 |
|---|---:|---:|---:|---:|---:|
| science | 57 | 35 | 47 | 53 | 21 秒 |
| alternative | 57 | 37 | 45 | 52 | 20 秒 |
| coin 固定正午 | 60 | 0 | 0 | 0 | 27,240 秒 |

[分层与复读结果](private/review.json)核对 83 份曲线十进制原始时间的分桶、1,364 条预报表项和三个独立试次、180 条工具轨迹。每种历表程序实际调用的 36 项表值均早于题面截止日。231 件[原件目录](private/sources.jsonl.gz)的 SHA-256 全部相符，包含 1 件可归档时标，其余原件仅限本地核验。首试在 [runs/v10](runs/v10)。

## 本地复现

在项目根执行。出卷和测评直接读压缩文件。每个新试次更换名字。

```powershell
python bench.py export --track satellites --split test --seed 619 --out satellites/blind/form619.jsonl.gz
python bench.py baseline --questions satellites/blind/questions.jsonl.gz --run satellites/runs/replay01
python bench.py baseline --questions satellites/blind/questions.jsonl.gz --method alternative --run satellites/runs/replay02
python -m research.registry verify --suite satellites
python -m research.satellite_review
```

恢复原件用 `python -m research.registry restore --suite satellites`，逐项对原摘要。已有原件时可顺序运行 `python -m research.calendar_tables`、`python -m research.supplements satellites`、`python -m research.satellites`。建库解析网页需要 Beautiful Soup 与 lxml，常规阅卷不依赖网页。与主卷同样保留每次输入、答案、错误、工具调用和独立补测。

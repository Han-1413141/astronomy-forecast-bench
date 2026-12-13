# 检索、取舍与复现记录

先检查本地缺口。只读比对的资料为命理专仓 coverage-review-index.json 的 159 条来源索引，以及 Divination Arena Bench v1.8 的公开说明和数据卡。后者为 249 案、245 组。两者没有以观测地点、排班时间和星历条件为输入的天象结果盲测。本项目没有读取其他基准的私有答案。

## 已形成的实测版本

下表取回时间用 UTC，主要观测来源以 [原件目录](../evidence/sources.jsonl) 为准。目录的 accessed_shanghai 为北京时间日期。程序原件、准入条件与检索失败分别记录。同表转录、修订、再次计算和同一次观测的多个通道都不增加独立数。

| 取回或核验时间 | 方法与入口 | 选择及变动 |
|---|---|---|
| 2026-12-12 14:29—15:53 | 英文关键词 new crescent sighting observations、KACST positive negative，HMNAO TN 69 表 4、2018Obs...138..267A。由论文反查 [开源转录](https://github.com/EmmaAlexander/mphys-moon/tree/84f75cae022852899e4b31817d6e59e60bced44e)。[Batalha 表](https://doi.org/10.1088/0067-0049/204/2/24) 与 [Holczer 逐次计时](https://doi.org/10.3847/0067-0049/225/1/9) | 首轮有月牙 620 站次、262 个朔望月和 245 个开普勒宿主。0.1 的合并快照还存着 22 道历表参照，不能把 887 行都报为实测。实测 865 题、507 组 |
| 14:34—15:20 | [ICOP 月档](https://astronomycenter.net/icop.html?l=en)，英文、阿拉伯地区地名、可见与未见报告。按原报告的逐项器材状态抽取。由 [Mendeley 数据](https://doi.org/10.17632/rs994bxgc4.1) 与 [GeoNames](https://www.geonames.org/) 核地名 | 初步唯一匹配 1,057 站次。随后按国家、行政区、地名别写和个案复核扩至 2,933 站次、164 朔望月。当前档案覆盖 210 个月份页面，7,402 条报告，另有 446 条地点无法唯一确认 |
| 15:02—16:45 | 日、英关键词 ILOC、IOTA、lunar occultation timings，CDS VI/132C 联查 I/291、I/239、I/131A。1992—2022 年分目录。星表可用日按原发布年代定 | 0.2 收 2,747 条。用月缘法向运动方向复核后，0.3 净减 2 条，补查早期星表与坐标基准再增 1,312 颗星。现有 4,057。更早的 1972—1991 记录暂不计，早版位置与后期改订未逐条分清 |
| 15:02—15:14，后核许可及日期至 18:03 | [NASA 行星参数库](https://doi.org/10.26133/NEA12) 按轨道周期、凌星历元、发布及发表日期查原论文，[Ivshina 与 Winn 表 4](https://doi.org/10.3847/1538-4365/ac545b) 核对 TESS 实测 | 4,915 次测时涉及 278 个对象。TIC 去重、排开普勒重叠、时标与先验归档检查后新增 155 组。0.2 合计 4,824 题，0.3 为 4,822，0.4 为 8,010，最终数量以对应版本快照为准 |
| 17:03—17:49 | 法、英、俄关键词 PHEMU、phénomènes mutuels、mutual phenomena、NSDC、Jupiter，查询 [IMCCE 原始文件目录](https://ftp.imcce.fr/pub/NSDC/jupiter/raw_data/phenomena/mutual/) 及同版资料 | 六次观测活动首次选入 560 次。用固定盲卷检查多极小值，排除外部预报或观测表确认的同一观测日两解共 4 组。保留 556 个事件。0.5 曾有 8,570 题，不能沿用该版被撤下的 4 题 |
| 17:51—18:06 | 从已迁移的 NASA 项目页追踪至 [IPAC 公开结果](https://epw.ipac.caltech.edu/results/) 及各目标原始 JSON。按 TDB、观测号、原曲线找配对 | 382 个目标中 100 个已与 TESS 重合，82 个按开普勒或身份可能重叠排除，另有 1 个 TIC 不唯一、147 个先验或真值条件不足、3 个原曲线未通过。新增 49 颗宿主星。0.6 为 8,615 题、5,488 组 |
| 17:39 起，2026-12-13 00:21 再核 | [Euraster](https://euraster.ericfrappa.com/results/) 年表，CDS VizieR 天体编目。检索 asteroidal occultations positive negative、orbital elements 1998、URAT1 position。由 [I/245 说明注 1](https://cdsarc.cds.unistra.fr/viz-bin/ReadMe/I/245?format=html&tex=true) 与独立 [JPL Horizons](https://ssd-api.jpl.nasa.gov/doc/horizons.html) 确定历元 | 2019 年起只发布至少一个阳性观测的事件，不能直接并入正负样本。1999—2018 年亦可能缺预报最长不足 1 秒的全阴性事件。历表 Ep 与原表说明冲突，抽 10 个小行星在两历元核对，参见 [逐项对照](../evidence/epoch_comparison.json)。只在独立出卷与验收后计入 |

在 PHEMU21、土星和天王星资料中另查 1970 年代、1995、2007、2009、2021 年测光、观测地和时间制。部分原表未给可用台址、日期或没有拟合测时的[原始曲线](https://ftp.imcce.fr/pub/NSDC/)。未完成匹配的材料只保留检索件。ExoClock 的论文汇总周期和归算历元不等同于逐次实测，未计入新的宿主星。

## 两套独立参照

2026-12-12 15:54—16:32 UTC，以汉文、日文、英文检索日食、日既、皆既、total solar eclipse historical observations、ΔT。按 [2016 年地球自转研究](https://doi.org/10.1098/rspa.2016.0404)、[2020 年修订](https://doi.org/10.1098/rspa.2020.0776)、[明代地方记录](https://doi.org/10.15940/j.cnki.0001-5245.2019.04.002)、[拜占庭](https://doi.org/10.1088/1538-3873/ac6b56)、[曲阜](https://doi.org/10.3847/2041-8213/ae0461) 与日本校勘资料逐条复核。相同事件按日组卷，29 场、39 地点。早期资料和更新版可能同源，重复见证与无法确定全食的文句列在 history_excluded.psv。JPL 对 39 地点的 78 次日月坐标请求为独立回算，不能再计 78 题。

2026-12-12 14:33—17:33 UTC，从 [USNO 数据接口](https://aa.usno.navy.mil/data/api.html) 取全球年表及 19 个站点的全覆盖机会。22 次验证后补至 2000—2026 年 60 场，1,167 个响应含 27 个年表。HTTP 400 仅在消息与官方不可见说明精确匹配时接受。更早的材料有不同历算基准，未把重复查询、不同站点和每一接触分别计题。

## 知识资料

初批从中国标准、香港和日本官署资料、美国海军天文台和 NIST 技术说明、IAU、NASA 食典和国际奥赛资料选 103 题。2026-12-12 17:00—18:42 UTC 补查 IERS 第 5 章、SOFA 2023-10-11 ANSI C 验证算例、2033 和 2034 年香港历表、紫金山天文台历书问答与日本国立天文台暦計算室。重要关键词有不定時法、定気法、夏時刻、置闰、三伏、天球中间原点、UT1、reference system transformation。www.pmo.cas.cn 的证书验证未通过，改用可正常验证的 pmo.cas.cn 同一公开页面。1.1 版保留 151 个概念，净增 48，4 个有重叠或明显互相提示的稿件移入撤下记录。文献家族整体留出。逐件定位在 [知识原件目录](../knowledge/private/sources.json)。

## 复现路径

1. 运行基线和评分只需项目根 README 的命令。工程本地保留 .work 研究件，受限资料不散发。
2. 复查原件可用 python -m research.registry verify 或 python -m research.registry restore --family KACST。未改动的归档从 evidence/archive 回填。本地 .work 下的网页只可用于核验。带查询参数和摘要的逐件目录是复查主索引，ICOP、USNO 与 JPL 各有请求清单。计时按 UTC 记录，缺少单独请求计时的早期文件取原件下载写入时间，time_source 字段标明。按文件计算 SHA-256，变化不能替代已有依据。
3. 重作资料处理需要 Python、requests、beautifulsoup4、lxml、PyMuPDF，原始月掩星表整理需要额外的临时 SQLite 空间。已在本地清理的只有可重建的工作索引，盲题、标准答案、逐题证据、候选和日志不依赖这些索引。批量复原应在自有项目的独立版本目录进行。 
4. 主处理模块依次为 research.historical、research.icop_parse、research.icop、research.kepler、research.tess、research.epw、research.occult、research.legacy、research.mutual、research.photometry、research.mutual_review。均采用 python -m 模块名。历史材料用 research.chronicle 后接 research.horizons，官方参照用 research.eclipse。主卷的 registry restore 在 ICOP、USNO 资料齐全时补齐缺失的请求索引。已存在的取回日志不覆盖。知识和小行星来源的取回或核对另加 --suite knowledge 或 --suite asteroid。新版本保留原版校验值和独立试次。
5. 触发默认大批下载、按知识答案生成程序、混入模拟题或扩大时间范围均不属于评分流程。新增线索在有原始记录、截止证据和判定单元后才计数。

## 欧洲小行星掩星，2026-12-12 至 13 日 UTC

- 12 日 16:55 至 17:28 依次查阅 [Euraster 的逐年表格与格式](https://euraster.ericfrappa.com/results/)，法、英文交叉检索 occultations astéroïdes résultats négatifs、asteroidal occultations negative reports。收齐 1997 至 2022 年文件以查刊登范围。2019 年起只刊有阳性站事件。早年短掩星也存在选择性刊登。P+ 预报行和原始观测行分离。
- 12 日 17:27 至 13 日 00:44 核对 [Batrakov 1998 轨道](https://cdsarc.cds.unistra.fr/viz-bin/ReadMe/I/245?format=html&tex=true)、Hipparcos、Tycho-2 与 UCAC 各版。13 日 00:21 至 00:39 用 [JPL Horizons](https://ssd.jpl.nasa.gov/api/horizons.api) 的元素和位置查询核订历元、量化外推误差。历元独立抽查和积分检查只作技术验证。早期 1,230 场为不完整查询期间的筛选观察值，未发卷和计分。
- 13 日 00:35 至 00:53 依原作者说明、ADS、CDS 编目以及 [IRSA TAP](https://irsa.ipac.caltech.edu/TAP/sync) 补取。URAT1 的 VizieR 按号过滤在已知恒星检验上返回空，通过 IPAC 的整数编码取回初批 153 条、早期可用年 93 条。另核 Tycho 初版 T49、PPM 北/南表、[UCAC4 说明](https://irsa.ipac.caltech.edu/data/USNO/UCAC4/ucac4.html)。UCAC4 有 67 个待查原号，IPAC 补得 66 个，另交叉核对 1,070 个。星表条数不是场次数。未取得唯一可靠星位的 TAC、GSC 和残缺编号保留排除记录。
- 13 日 00:54 至 00:59 首次冻结 1,862 场。原始星表行、逐站复核、4 项离线对照、日期和站点相关性见 [扩展数据说明](../asteroid/README.md)。独立新增仅此 1,862 个小行星事件。逐件 URL、取回日期和摘要见 [原始目录](../asteroid/private/sources.jsonl.gz)。报告口径调整及其他质量检查不增加案例。

## 跨行星测光扩展，2026-12-12 至 13 日 UTC

- 12 日 17:11 至 18:33，从 [IMCCE 早期木卫](https://nsdb.imcce.fr/obsphe/obsphe-en/Jmu/phemu73-79-data/)、[土卫 1995](https://ftp.imcce.fr/pub/NSDC/saturn/raw_data/phenomena/mutual/1995/)、[2009](https://ftp.imcce.fr/pub/NSDC/saturn/raw_data/phenomena/mutual/2009/)、[天卫](https://ftp.imcce.fr/pub/NSDC/uranus/raw_data/phenomena/mutual/2007/)与[巴西观测](https://arxiv.org/abs/2310.00807)取得 164 件测光文件及论文线索。关键词包括 phénomènes mutuels courbes de lumière、raw photometry mutual events、satélites galileanos。只按原始文件计数，尚不将多通道计为多场。
- 13 日 00:53 至 00:55，[PDS 当年表](https://pds-rings.seti.org/rpx/tucson_1994/rpx_bdl/table5.dat)、[TASS 与 D93](https://ftp.imcce.fr/pub/ephem/satel/phesat09/)、[LA06 和 GUST86](https://ftp.imcce.fr/pub/ephem/satel/pheura07/)提供活动前对照，共解析 1,364 项，零项解析失败。预报表本身没有实测新增。
- 13 日 01:08 至 01:17，[2021 年国际木卫原始点](https://nsdb.imcce.fr/obsphe/obsphe-en/Jmu/phemu21-data/light-curves-points/)共编目 85 件，先取 18 件，针对未覆盖事件补查 7 件。核对同站质量、[论文站表](https://academic.oup.com/view-large/374550301)和历史各系列的原表与转录。大文件保留候选，已计分场次的备用通道不另提取。
- 13 日 01:18 至 01:30，189 条曲线经独立分桶及站位校核，原先 5 批贡献 44 个独立事件，国际记录 16 个。新增合计 60。其余 23 条佐证、106 条排除。核验 231 件原件、三试次及行星历表使用日。 [逐件入口和摘要](../satellites/private/sources.jsonl.gz)及[每组证据和重建命令](../satellites/README.md)保留。

## 东亚史料扩查，2026-12-13 01:22 至 01:45 UTC

- 检索明代地方志、朝鲜王朝实录、承政院日记，换用汉字与韩语词组 日當食不食、日食初虧、조선시대 일식 관측。明代材料涉及原卷条目。韩国科研院所会议文集 [김동빈 2005，附录一和二](https://harg.kasi.re.kr/pro_plus/down/200511/200511_079-092.pdf#page=12)给出新的 18 项校勘线索，附录二的现代计算只参与对日。
- 01:28 至 01:39 逐条对照[国史编纂委员会](https://sillok.history.go.kr/id/kca_10710001_001)、[古籍转录](https://zh.wikisource.org/wiki/承政院日記/英祖/十一年/九月)、[宫区](https://whc.unesco.org/en/list/816/maps)、[城址](https://whc.unesco.org/en/list/1278/maps/)。国史网站直取返回错误页，维基接口返回 403。仅记录网页公开显示的原段指纹，没有整件哈希的明列范围。1627 年两书同日异文，1406 年已有事件，另 4 项地点或证据不足。[逐项取舍（完整包）](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip)保留。
- 01:40 至 01:45 以 NASA 食典 1301–1400、1401–1500、1601–1700、1701–1800 四个世纪表逐行对照全球食甚及历日，核实 12 个干支。日期跨界按本地太阳日解释，命中不作为纳入条件。[12 项新增](../annals/README.md)为史料层，实测没有增加。

## TESS 食双星后测，2026-12-13 UTC

- 01:32 至 01:46，英文、德文和捷克语检索 eclipsing binaries minima、BAV Minima、O−C、zákrytové dvojhvězdy、AAVSO Eclipsing Binary、[BAV](https://www.bav-astro.eu/)、[捷克 O−C](https://var.astro.cz/ocgate/)、[Kepler 食双星目录](https://keplerebs.villanova.edu/)。未直接取得带历史版本且能排除重叠的测时配对。J/AJ/142/160、147/119、151/68、159/189、170/214 在 .work/eb 中先取字段信息。首轮新增 0。
- 01:46 至 01:54，改用 [Harvard VizieR 的小型 TSV 查询](https://vizier.cfa.harvard.edu/viz-bin/asu-tsv) 和期刊 DOI，核对 [早期星表](https://doi.org/10.3847/1538-4365/ac324a) 与 [2025 年测时论文](https://doi.org/10.3847/1538-3881/ae0f9e)。取得 152 系统、C1 全表计数 3,610。截止前 376 条作编号核验，测量窗口起点之后 C1 共 1,564 行，C2 共 6,621 行。按记录号及每星行数核查分块完整性。C2 及晚期汇编不作当时已知输入。
- 02:00 至 02:07，先查 CDS 交叉表，改用 [NASA 行星档案 TAP](https://exoplanetarchive.ipac.caltech.edu/TAP/sync) 和 [SIMBAD](https://simbad.harvard.edu/simbad/sim-id?Ident=V%2A+V1143+Cyg)。核对旧实测卷全部 449 个宿主位置，合并两对同名或疑似污染近邻。按 [MIT 运行表](https://tess.mit.edu/public/files/TESS_FFI_observation_times.csv) 与 [MAST](https://mast.stsci.edu/api/v0/invoke) 的 8 个目录查询锁定标准两分钟产品。剔除超出原文明确上限的后期扇区。初筛数字不计入题量。
- 02:08 至 02:17，向 [STScI 开放存储](https://registry.opendata.aws/mast-tess/) 请求 Range 部分内容。首批 13 争议和 18 单项中发现 15 条单项中心无合格点。核实[档案质量位](https://outerspace.stsci.edu/spaces/TESS/pages/14563420/2.0%2B-%2BData%2BProduct%2BOverview)，标志 4096 涉及散射光，16384 涉及校准。说明网页只核对在线表格，未保存完整页面。按[追加的准入条件](binary_protocol.md)查后续合格机会，增加 6 个系统、另 2 个有分歧。抽查 9 个双拟合。精确读取记录见 [42 组局部片段（完整包）](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip)。
- 02:17 至 02:19，最终增加 82 个系统，另 70 个不计。[定位清单](../binary/private/sources.jsonl.gz) 含完整查询地址、访问时间、摘要和许可。82 条 C1、162 条合格 C2、202 条已入选系统的前期测时、42 组局部光变、三个程序首试均已复核。

## Kepler 首次主食，2026-12-13 UTC

- 02:20 至 02:23，将查找改为 Kepler individual eclipse times、ETV archive、T0、UTC、BJD。筛查 J/AJ/170/214、159/189、150/178、147/45 及 J/MNRAS/455/4136、448/946。前两项是地面多源小表，另留候选。Borkovits 等的轨道解只能作旁证，同一批 Kepler 宿主不能按另一论文重复计入。发现 [Gies 全任务测时](https://arxiv.org/pdf/1510.01950#page=3)及 [Conroy 逐食偏差](https://arxiv.org/pdf/1306.0512#page=4)有可核对时标的后续实测。
- 02:23 至 02:28，查 [MAST 旧产品时间勘误](https://archive.stsci.edu/kepler/timing_error.html)、[DR22 公告](https://archive.stsci.edu/kepler/release_notes/release_notes22/DataRelease_22_20130802.pdf#page=6)、[官方目录格式](https://keplerebs.villanova.edu/about)、[2011 年早期时刻来源](https://arxiv.org/pdf/1103.1659#page=9)。VizieR 部分 ReadMe 静态地址返回 404，改用 [ASU TSV](https://vizier.cfa.harvard.edu/viz-bin/asu-tsv) 的字段说明与完整参数。27 个目标 441 个同次测量支持名义时刻加 O−C 的定义。Gies 2012 与 2015 直接配对。
- 02:28 至 02:35，经 2,177 行早期表、41 个 Gies 系统、1,274 个 Conroy 目标合并出 1,284 个 KIC。NASA 档案旧接口未返回可用历史表，使用原论文指定版本。固定起点，按周期分块查询，覆盖指定时点前后相邻主食。另取 [Kirk 2016](https://doi.org/10.3847/0004-6256/151/3/68) 和 [Coughlin](https://cdsarc.cds.unistra.fr/viz-bin/cat/J/AJ/147/119) 核主次食及混淆。529 为未完成质控的预览数。
- 02:35 至 02:40，104 条偏差等于编目端点。按[补充质量条件](kepler_eb_protocol.md)剔除依赖这些数值的 16 个初筛目标。MAST 普通下载入口 503，改用 [Kepler 公开云档案](https://registry.opendata.aws/mast-kepler/) 的 HTTP 206 区间读法，检查 15 个产品。保留[精确位置（完整包）](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip)。论文冲突、单值裁切等不重复计数。
- 02:40 至 02:43，最终新增 513 个独立 KIC，Conroy 478、Gies 35，771 个候选排除。40 件登记来源及 30 个片段、两次独立抽取的窄窗、1,026 行前后主食和三种程序轨迹均已查核。[原件索引](../kepler_eb/private/sources.jsonl.gz)与[敏感性](../kepler_eb/private/review.json)按卷保存。
## 2026-12-13 日本编历和唐代历志，UTC

- 02:45—02:54。查日本国立天文台[朔旦冬至](https://eco.mtk.nao.ac.jp/koyomi/wiki/C2C0B1A2C2C0CDDBCEF12FBAF3C3B6C5DFBBEA.html)、[暦月・節月データベース](https://eco.mtk.nao.ac.jp/cgi-bin/koyomi/caldb_s.cgi)与[使用规定](https://eco.mtk.nao.ac.jp/koyomi/site/)。检索日文「宣明暦、朔を調整、臨時朔旦冬至」。[其他历日查询的说明](https://www.wagoyomi.info/note.html)同样引用内田正男，未计独立证源。用[选择记录](koyomi_plan.md)固定对照年，候选每年一题。
- 02:54—03:01。按每小批至多 8 个请求、间隔至少 3.5 秒取年度表，原件读入时逐份检验。74 年 938 月，50 个闰年，两个闰十一月。冬至序列与逐年表无未解决的日期冲突。未计同一年月份、干支或冬至为额外题目。[回取参数及哈希](../koyomi/private/sources.jsonl.gz)。
- 02:59—03:05。查[京都大学卷页](https://rmda.kulib.kyoto-u.ac.jp/item/rb00005880?page=106)、[国书数据库](https://kokusho.nijl.ac.jp/biblio/100238405/52)、[天文月报 1942 年第 8 号](https://www.asj.or.jp/geppou/archive_open/1942/pdf/194208.pdf#page=4)。原图未逐字校勘，不据搜索片段加题。核[《日本三代实录》卷四](https://zh.wikisource.org/zh-hant/日本三代實錄/卷第四)贞观二年闰十月廿三日、廿五日以及十一月丁丑条，为 860 年改定提供旁证。网页简述的月份须以卷内闰月标目核对。新增 74 个历日校勘年份，实测和知识各新增 0。独立程序复核 864 个相邻月长、全部干支和 222 条轨迹。
- 同期检索中文「麟德历、期实、进朔、消息积、定朔」及日文「儀鳳暦、進朔、宣明暦」。[《新唐书》历二](https://ancient-china-books.github.io/xintangshu/OEBPS/Text/4139.html)和[日本国立天文台儀鳳暦](https://eco.mtk.nao.ac.jp/koyomi/wiki/B5B7CBB1CEF1.html)用于交叉核对。部分数字本的期实末位不同。保留 16 份[候选题稿（完整包）](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip)及[题源信息（完整包）](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip)，不混入 1.1 版知识卷。

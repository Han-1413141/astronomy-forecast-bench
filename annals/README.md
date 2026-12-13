# 朝鲜王朝日食记载 1.0.0

此卷考查能否预报宫区候日记录会否报告日面亏缺。取 1393 至 1742 年的 **12 场日食，7 次报见、5 次明确未见**。现场记述较详的 8 场占 6 次报见和 2 次未见，其余 4 场依当时都城定位，1 次报见和 3 次未见。两类均为史料判读。本卷只与历史文献的记载比对，独立于主实测和现代食典。

### 事件与时标

1. 逐条核读金东彬（김동빈）[2005 年韩国天文研究院会议文集 pp.79–92](https://harg.kasi.re.kr/pro_plus/down/200511/200511_079-092.pdf#page=12)附录一的 18 场。每个入选条目都回查古籍正文，保留原段的短句、卷日、原段文字摘要和可复核的出处。逐条见[核读表（完整包）](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip)及[标准答案（完整包）](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip)。天象预报、礼仪命令、只说停朝以及仅有事后赏赐不足以单独判分。没有记载不推断为未见。
2. [太宗七年](https://sillok.history.go.kr/id/kca_10710001_001)有候测时段却未见。[成宗四年](https://sillok.history.go.kr/id/kia_10404001_001)起初未见，后来见亏并复圆。[英祖十一年](https://zh.wikisource.org/wiki/承政院日記/英祖/十一年/九月)的宫中记录补足实录的概述。1627 年[仁祖实录](https://zh.wikisource.org/wiki/朝鮮王朝實錄/仁祖實錄/五年)记当食未食，[承政院日记引经筵日记](https://zh.wikisource.org/wiki/承政院日記/仁祖/五年/七月)记日食，保留分歧。1406 年与原史料卷为同一事件。另有 4 场未确认观测地点、实见根据或日期，合计 [6 个未入选事件（完整包）](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip)。
3. 使用附录二的 JDE 和[食典](https://eclipse.gsfc.nasa.gov/SEcat5/SE1401-1500.html)事件号核对对应关系。两者全球食甚相差至多 58.96 秒，只用于识别同一天象。核对原历日和干支后统一在盲卷使用延伸格里高利历，提前 30 个地方平太阳日。1412 年第 08117 号全球食甚为儒略历 8 月 7 日晚，东经约 127 度的当地日期已是 8 日。题面只看当地日期，不给全球食甚、食分、文献、食典编号或记录内容。
4. 开京、汉阳代表点取 UNESCO [开城宫区 1278rev-001](https://whc.unesco.org/en/list/1278/maps/) 和[昌德宫 816](https://whc.unesco.org/en/list/816/maps)，都城迁移按[首尔史](https://english.seoul.go.kr/seoul-views/meaning-of-seoul/1-history/)与[汉阳再迁都](https://contents.history.go.kr/mobile/kc/view.do?levelId=kc_i306100)定位。1393 年采用开京。城市内具体庭院可能不同。评测只判记录所示有无亏缺，未见也可能涉及天气、器材、时段或记录习惯。

### 核验与使用

在项目根运行。对每题仅交 id 与布尔值 seen，弃答只填 id 及 abstain=true。全部首试已封存于 [runs/v10](runs/v10)。

```powershell
python -m research.annals
python bench.py export --track annals --split history --seed 478 --out annals/blind/form478.jsonl.gz
python bench.py baseline --questions annals/blind/questions.jsonl.gz --run annals/runs/replay01
python -m research.annals_verify
```

现代几何基线以当地日期搜索宫区日食，检查偏食阶段太阳中心能否到达 −0.8333° 以上。与史料 12/12 相符。总报见、总报未见、固定随机各为 7/12、5/12、3/12，对应均衡准确率为 50%、50%、24.29%。12 例是校勘者选择的强证据事件，只有两个城市，有现代食典辅助定位和文献筛选效应，不能推及全部史料或历史上实际预报能力。

2026-12-13 通过网页检索核对原文和附录。直连国史编纂委员会的本地请求返回错误页，维基接口返回 403。会议论文与完整世纪表超过当轮轻量取回上限。**本卷完整原网页归档为 0**。不把页面错误、未完成下载或转录摘要写成原文件校验。核验先按对应卷日转到古文段落，去除空白及 Unicode 标点和符号，以 UTF-8 算 SHA-256。食典行按网页显示顺序去链接及行号，空白折叠为一个半角空格。文字与整件校验分列。核对自行取回的原段可用 `python -m research.annals_verify --number 08107 --passage annals/local/08107.txt`。短引以核读表为准，各权利与取得时间见逐题 evidence。

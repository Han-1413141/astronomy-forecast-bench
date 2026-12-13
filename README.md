# 天象观测预报与历算 AI 基准集

2024 年 8 月 4 日，萨拉热窝附近的一组观测者计划在日落后寻找新月。[主卷第一题](blind/questions.jsonl#L1)把预报时间定在当地平太阳时正午。模型知道日期和地点，看不到当晚天气，要预报这组人能否看见月牙。按当晚记录，肉眼或目视光学设备观测成功均算看见。

![11,132 道观测预报题，8,005 个事件或对象组](assets/overview.svg)

**[下载盲卷](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-blind.zip) · [下载完整研究包](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip) · [评测指南](评测指南.md) · [各卷成绩](交接.md) · [校验与署名](下载与复现.md)**

## 小行星掩星的两种预报

[小行星掩星卷](asteroid/README.md)收录 1,862 场观测，涉及 4,226 个站次。轨道和星表资料截至观测日前七天，站址和设备按实际观测记录给定。模型要列出实际记录到掩星的全部站点。多报或漏报一站，整场都不得分。

有 1,531 场所有站都报告未见。每题都交空名单，整场命中率就有 **82.22%**，却在至少一站看见掩星的 331 场中全部答错。

| 离线程序 | 全部场次名单全对 | 至少一站看见时名单全对 | 站次均衡准确率 |
|---|---:|---:|---:|
| [各站均报未见](asteroid/runs/v10/negative/summary.json) | 1,531 / 1,862 | 0 / 331 | 50.00% |
| [按轨道积分预报](asteroid/runs/v10/science/summary.json) | 1,517 / 1,862 | 8 / 331 | 51.28% |

轨道积分程序在 749 个看见的站次中判对 31 个，在 3,477 个未见的站次中判对 3,422 个。两类正确率的算术平均值就是站次均衡准确率。

## 任务与规模

10 份试卷共 11,458 个题号，其中 11,132 道观测预报题涉及 8,005 个事件或对象组。观测预报按任务、来源和分卷报告，历史记录、历表计算、古历校勘和知识题分别计分。现有成绩全部来自离线程序，尚未发布人类或大模型成绩。

| 任务 | 题数 | 核对依据 |
|---|---:|---|
| [观测预报主卷](DATA_CARD.md) | 8,615 | 月牙可见性、月掩星接触时刻、系外行星凌星与木卫光变记录 |
| [小行星掩星](asteroid/README.md) | 1,862 | 各站明确报告的看见与未见 |
| [卫星测光](satellites/README.md) | 60 | 木星、土星与天王星卫星实测光通量最低的分钟 |
| 食双星主食 | 595 | [TESS 指定轨次 82 题](binary/README.md)与 [Kepler 开测后首次主食 513 题](kepler_eb/README.md)的实测中心时刻 |
| 历史天象 | 41 | [日全食地点 29 题](history/blind/questions.jsonl)与[朝鲜王朝日面亏缺记录 12 题](annals/README.md) |
| [日食计算](reference/blind/questions.jsonl) | 60 | 美国海军天文台历表中的食甚地点与时刻 |
| [日本古历校勘](koyomi/README.md) | 74 | 当年实际采用的十一月初一 |
| [历算专业知识](knowledge/README.md) | 151 | 文献规定、计算规则和数值容差 |

## 试答与复现

每题另开会话，只发送盲卷中的一行完整 JSON。萨拉热窝这题沿用 `A779ef0cc57cf4e6f40`，用布尔字段 `seen` 提交 `true` 或 `false`。评测者单独保管研究包，受试模型不得检索事后观测记录。

复现「各站均报未见」时，在完整研究包根目录用 Python 3.11 或更高版本运行。每次使用新目录。

```bash
python -B -X utf8 bench.py baseline --method negative --questions asteroid/blind/questions.jsonl.gz --run asteroid/runs/negative01
```

在 `asteroid/runs/negative01/summary.json` 中查看 `partitions[0].summary.strict_hits`，核对整场命中数。同级的 `event_by_visibility` 按可见情况分组，`mixed` 与 `all` 合起来就是至少有一站看见的 331 场。

[数据卡](DATA_CARD.md) · [原始资料目录](evidence/sources.jsonl) · [研究记录](research/SEARCH.md) · [五术 AI 基准集总目录](https://github.com/Han-1413141/five-arts-bench)

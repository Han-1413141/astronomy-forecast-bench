# 历算专业知识卷

[基准集首页](../README.md) · [151 道盲题](blind/questions.jsonl) · [题目统计](private/counts.json) · [来源索引](private/sources.json) · [完整研究包](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip)

> 1994 年 6 月 30 日零时起的一天有 86,401 个 SI 秒。按 UTC 准儒略日约定，把该日实长均分成一个日小数。仪器记录的日小数为 0.99999，求还原到这一天的时、分、秒，末项保留五位小数。

这是题号 `Kcf14c852f9b3b5cc00` 的[向量题](blind/questions.jsonl#L5)。题面指定了当天的实际秒数、计时约定和精度。模型要按顺序交三个数字，三项误差都在规定范围内才得一分。观测预报卷核对实际观测记录，知识卷核对给定条件下的计算和文献判读，两者分开计分。

## 151 题如何划分

知识卷版本为 1.1.0。按能力分为理解 20 题、辨析 37 题、推理 43 题、应用 51 题。每个概念使用一个题号。同一文献家族的网页和材料放入同一分卷，便于观察更换资料来源后的表现。不同机构仍可能讨论相同的物理关系。

| 分卷 | 题数 | 主要来源与考查内容 |
|---|---:|---|
| 开发 `dev` | 40 | 《历书解释补编》、美国海军天文台。涵盖恒星时、天文时间、月相、出没定义与历史历法 |
| 测试 `test` | 52 | 中国农历国家标准、紫金山天文台、香港天文台、日本国立天文台、美国国家标准与技术研究院和 IERS。区分民用历日、节令、历史时制与气象条件 |
| 来源留出 `holdout` | 59 | NASA 食典、IAU 2015 年名义常数、IAU SOFA 2023-10-11 版、国际天文与天体物理奥赛几何资料。涉及数值校验、常数换算和几何推理 |

历史时间制度只在题目指定的时期内使用，日本天保历的规则不外推到现代中国农历。SOFA 题采用公开数值验证算例校准。多家机构对同一案例的记载只作旁证。

## 作答与判分

每次将一行完整题面交给模型，保留 `id`、`prompt` 及该题的 `options`、`length`、`absolute_tolerance` 等字段。每题返回一行 JSON，只含原始 `id` 和 `answer`。明确弃答时改为 `{"id":"题号","abstain":true}`。附加解释、额外字段和多选均不得分。

| `format` | 题数 | `answer` 的判分规则 |
|---|---:|---|
| `number` | 70 | 一个有限数值，不加单位。绝对误差不超过 `absolute_tolerance` |
| `vector` | 21 | 数值数组，长度和顺序须符合题意，逐项检查绝对误差 |
| `text` | 14 | 短语或代码，按 Unicode NFKC 规范化、去除首尾空白并忽略大小写，再与预先登记的写法匹配 |
| `letter` | 46 | 单个选项字母 A、B、C 或 D |

[评分程序](score.py)按原始题号匹配答案，分卷报告全卷准确率、作答覆盖率、有效作答准确率及净效用。弃答、漏答和格式错误均保留在全卷准确率的分母中。另按能力、难度、题型和来源列出明细，并计算每次移除一个来源家族后的准确率。

## 在本地运行

先解压[完整研究包](https://github.com/Han-1413141/astronomy-forecast-bench/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip)，在含 `knowledge_bench.py` 的根目录使用 Python 3.11 或更高版本。Git 克隆可浏览全部题面和程序，导出分卷与判分还需要完整包中的 `knowledge/private/keys.jsonl`。无需重建题库。

下例导出 52 道测试题并运行两组离线对照。`--seed` 控制题序。导出文件和试次目录应使用新名称。

```powershell
python -B -X utf8 knowledge_bench.py export --split test --seed 2219 --out knowledge/blind/test_2219.jsonl
python -B -X utf8 knowledge_bench.py baseline --questions knowledge/blind/test_2219.jsonl --method rules --run knowledge/runs/test_rules01
python -B -X utf8 knowledge_bench.py baseline --questions knowledge/blind/test_2219.jsonl --method random --run knowledge/runs/test_random01
```

省略 `--questions` 可在全部 151 题上运行内置程序。要给模型评分，先把同一份 52 题测试卷的回答存入 `incoming/knowledge.jsonl`。如有已移除凭据的原始请求和响应目录，可在评分命令后加 `--raw-dir incoming/knowledge_raw`。

```powershell
python -B -X utf8 knowledge_bench.py score --questions knowledge/blind/test_2219.jsonl --answers incoming/knowledge.jsonl --run knowledge/runs/import01
python -B -X utf8 attempt.py knowledge/runs/import01
```

在 `knowledge/runs/import01/summary.json` 查看汇总，`by_item.jsonl` 查看逐题状态。首试与补测分开保存，详见[评测指南](../评测指南.md)。

## 离线程序对照

[公式程序](baseline.py)根据题干识别可处理的计算题，再调用[计算规则](calculations.py)。它在测试卷答对 22 题，另 30 题弃答，按 52 题计算的准确率为 42.31%。固定随机程序只答四选一题。表中成绩均来自程序，未测试人类或大模型。

| 分卷 | 公式程序答对 / 全卷 | 公式程序弃答 | 随机程序答对 / 选择题 |
|---|---:|---:|---:|
| 开发 | 28 / 40 | 12 | 3 / 9 |
| 测试 | 22 / 52 | 30 | 6 / 21 |
| 来源留出 | 37 / 59 | 22 | 3 / 16 |

[公式程序结果](runs/v11/rules/summary.json) · [固定随机结果](runs/v11/random/summary.json)

## 核对原稿与来源

[来源索引](private/sources.json)列出使用条件、查阅日期、URL 和 SHA-256。完整包中 `knowledge/private/keys.jsonl` 的 `evidence` 字段可定位到条文、表行、页码或函数校验例。撤下的争议题和重复算例及其原因见完整包中的 `withdrawn.jsonl`。

仅在需要从题簿重建时，另解压一份完整研究包，在根目录运行 `python knowledge_bench.py build`。该命令会重写知识卷题面、判分文件和统计。原始题簿位于 `knowledge/private/bank/`，每个非注释行记录概念、能力、难度、来源、定位、答案格式、题干、标准值与依据。M 代表单选，原稿首项为正确答案，出卷时按文献家族分组打乱选项。T 代表限定短语，N、V 后的数值为绝对误差上限。编译器从题干和概念生成题号，并记录各题摘要。来源文件更新时另立版本，保留原有判分依据。

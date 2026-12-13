# 历算专业知识卷

这里考查能否在给定版本和条件下理解、辨析、推理和计算。题目与观测预报分别运行。作答端一次只看 [盲题](blind/questions.jsonl) 的一行，不能读取知识原稿、解释或其他试卷。

1.1.0 版含 151 题。理解 20、辨析 37、推理 43、应用 51。答案中有 70 个单值数、21 个定长数值向量、14 个限定短语、46 个四选一。每个概念只用一个题号，撤下的同一历年争议、重叠算例及理由另存 [withdrawn.jsonl（完整包）](https://github.com/Han-1413141/astro-calendar/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip)。概念数量不等于统计上相互独立的材料数量。按整组文献来源留出，并列每个来源的表现。

## 材料边界

- 开发部分使用《历书解释补编》和美国海军天文台资料。包括恒星时、天文时间、月相、出没定义和历史历法。
- 测试部分使用中国农历国家标准、紫金山天文台、香港天文台、日本国立天文台、美国国家标准与技术研究院、IERS 等资料。题干区分民用历日、历书中的传统节令、历史时制和实际气象。日本天保历的约束不外推到现代中国农历。
- 来源留出包括 NASA 食典、IAU 2015 年名义常数、IAU SOFA 2023-10-11 版本及国际天文与天体物理奥赛几何资料。SOFA 给出的是独立公开的数值验证算例，题目以这些数值校准，不调用 SOFA 函数生成答案。历史时间制类题限定适用区间。
- 同一家族的多个网页整体放进一个分卷。不同机构可能解释相同的基础物理关系，来源留出用于检查换来源后的表现。不同机构回答同一案例的资料只作为旁证。许可、查阅日期、URL 和字节校验值在 [sources.json](private/sources.json)。[keys.jsonl（完整包）](https://github.com/Han-1413141/astro-calendar/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip) 的 evidence 定位到条文、表行、页码或函数校验例。

## 独立运行

在项目根使用下列命令，每次使用新目录。

```powershell
python knowledge_bench.py build
python knowledge_bench.py export --split test --seed 2219 --out knowledge/blind/test_2219.jsonl
python knowledge_bench.py baseline --method rules --run knowledge/runs/local_rules
python knowledge_bench.py baseline --method random --run knowledge/runs/local_random
python knowledge_bench.py score --questions knowledge/blind/test_2219.jsonl --answers incoming/knowledge.jsonl --raw-dir incoming/knowledge_raw --run knowledge/runs/import01
```

每题交一个 JSON 对象，含 id 和 answer。数值和数组按盲题的绝对容差核验，数组顺序与维数须完全一致。短语按 Unicode NFKC、大小写和首尾空白归一后，匹配预登记的有限写法。单选只接受一个字母。任何解释、附加字段或多选都不得分。弃答只交 id 与 abstain=true。首试和补测使用项目根的 attempt.py 管理。题号前缀 K 与实测分开。

## 1.1 程序基线

| 分卷 | 题数 | 公式程序答对 | 弃答 | 固定随机四选一答对 / 尝试 |
|---|---:|---:|---:|---:|
| 开发 | 40 | 28 | 12 | 3 / 9 |
| 测试 | 52 | 22 | 30 | 6 / 21 |
| 来源留出 | 59 | 37 | 22 | 3 / 16 |

[公式程序](baseline.py) 和 [计算规则](calculations.py) 仅读盲题，使用人工编写的中文解析条件与标准公式。程序了解题型，选择性回答可解析题目。随机程序只回答选择题，其他类型弃答。主要指标为包含弃答在内的准确率。另报条件准确率、作答覆盖、净效用、能力、难度、题型、来源和依次剔除一个来源的敏感性。见 [完整结果](runs/v11/rules/summary.json) 与 [随机对照](runs/v11/random/summary.json)。这些是程序结果，没有人类或大模型实测成绩。

## 复核

[bank（完整包）](https://github.com/Han-1413141/astro-calendar/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip) 的每个非注释行含概念、能力、难度、来源、定位、答案格式、题干、标准值和依据。M 表示单选，作者原稿首项为正确答案，出卷时逐家族分块确定答案位置，再按题号重排其余项。T 表示固定文本集合，N、V 后的数值为绝对误差上限。编译按题干和概念派生题号，逐题冻结摘要。编译器不推导知识答案。同一来源文件更新须另立版本，防止换卷时无声改动依据。

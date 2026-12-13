# 历算 · 真实天象预报与实测

给出事前的观测条件，预报后来实际看到了什么、在什么地方看见、何时发生。实测 **11,132 题、8,005 个事件或实体组**。另设历史观测判读 41 题、日食计算参照 60 题、日本古历校勘 74 题、专业知识 151 题。五类各自出卷和报告，不计算总分。

**[下载盲卷](https://github.com/Han-1413141/astro-calendar/releases/download/v1.0.0/astro-calendar-v1.0.0-blind.zip) · [下载完整研究包](https://github.com/Han-1413141/astro-calendar/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip) · [发布页与校验值](https://github.com/Han-1413141/astro-calendar/releases/tag/v1.0.0) · [使用与署名](下载与复现.md)**

克隆仓库可浏览题面、程序、索引和汇总。评测者请使用完整研究包，包含本页所列裁判文件、可分发原件及试次。答案随完整包公开，盲测须隔离答题环境。现有成绩全部来自离线程序。详见[各卷结果](交接.md)和[数据卡](DATA_CARD.md)。

## 答题端只需要一份盲卷

| 用途 | 发给答题端的文件 | 留在评测端的文件 |
|---|---|---|
| 真实观测预报 | [blind/questions.jsonl](blind/questions.jsonl) | [private/keys.jsonl（完整包）](https://github.com/Han-1413141/astro-calendar/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip) |
| [小行星掩星实测](asteroid/README.md) | [压缩盲卷](asteroid/blind/questions.jsonl.gz) | [压缩真值（完整包）](https://github.com/Han-1413141/astro-calendar/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip) |
| [跨行星卫星测光](satellites/README.md) | [压缩盲卷](satellites/blind/questions.jsonl.gz) | [压缩真值（完整包）](https://github.com/Han-1413141/astro-calendar/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip) |
| [TESS 食双星主食](binary/README.md) | [压缩盲卷](binary/blind/questions.jsonl.gz) | [压缩真值（完整包）](https://github.com/Han-1413141/astro-calendar/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip) |
| [Kepler 首次主食](kepler_eb/README.md) | [压缩盲卷](kepler_eb/blind/questions.jsonl.gz) | [压缩真值（完整包）](https://github.com/Han-1413141/astro-calendar/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip) |
| 历史天象 | [history/blind/questions.jsonl](history/blind/questions.jsonl) | [history/private/keys.jsonl（完整包）](https://github.com/Han-1413141/astro-calendar/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip) |
| [历史日面亏缺记录](annals/README.md) | [压缩盲卷](annals/blind/questions.jsonl.gz) | [压缩真值（完整包）](https://github.com/Han-1413141/astro-calendar/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip) |
| 官方历表参照 | [reference/blind/questions.jsonl](reference/blind/questions.jsonl) | [reference/private/keys.jsonl（完整包）](https://github.com/Han-1413141/astro-calendar/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip) |
| [日本古历校勘](koyomi/README.md) | [压缩盲卷](koyomi/blind/questions.jsonl.gz) | [压缩真值（完整包）](https://github.com/Han-1413141/astro-calendar/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip) |
| 专业知识 | [knowledge/blind/questions.jsonl](knowledge/blind/questions.jsonl) | [knowledge/private/keys.jsonl（完整包）](https://github.com/Han-1413141/astro-calendar/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip) |

压缩扩展是标准 gzip，所有命令可直接读 `.jsonl.gz` 的题面。普通版和扩展卷均为每题一行 JSON。题干写明任务、输出字段、单位和容差。答题时每题新建上下文，只读该行。每行交一个带原始 id 的 JSON 对象。字段名、大小写、真假值类型按题干。只看最终答案，不收过程分。显式弃答格式为 `{"id":"题号","abstain":true}`。

建议先在 dev 调通，锁定模型版本、提示词、工具白名单、时间预算、随机种子和采样参数，再开启 test，最后首次开启 holdout。试卷已固定混排。目录名、站点映射、来源、分卷、运行日志、技术夹具、知识库和本说明均不进入答题上下文。只复制盲卷到隔离环境。离线问答与允许本地星历工具的结果分别报告。历史回放无法排除预训练记忆，联网反查历史答案会使成绩失去预报含义。

## 本地运行

用 Python 3.11 或更新版本，在项目根执行。出卷、评分和内置程序基线可离线运行。项目附带 MIT 许可的 Astronomy Engine 2.1.19 纯 Python 包。构建只从整理好的事实和知识原稿生成，原始资料清洗另见 [数据卡](DATA_CARD.md)。

```powershell
# 先进入解压出的项目根目录
$env:PYTHONUTF8='1'
$env:PYTHONDONTWRITEBYTECODE='1'
python bench.py build
python knowledge_bench.py build
python bench.py export --track koyomi --seed 420 --out blind/koyomi_420.jsonl.gz
python bench.py export --track kepler_eb --split holdout --seed 411 --out blind/kepler_eb_411.jsonl.gz
python bench.py export --track binary --split test --seed 312 --out blind/binary_312.jsonl.gz
python bench.py export --track satellites --split test --seed 619 --out blind/satellites_619.jsonl.gz
python bench.py export --track asteroid --split holdout --seed 910 --out blind/asteroid_910.jsonl.gz
python bench.py export --split test --seed 19017 --out blind/test_19017.jsonl
python bench.py export --track crescent --split holdout --seed 3902 --out blind/crescent_3902.jsonl
python knowledge_bench.py export --split holdout --seed 814 --out knowledge/blind/holdout_814.jsonl
```

不指定 `--track` 时 `dev`、`test`、`holdout` 只导出主实测卷相应分卷。历史日面亏缺另用 `--track annals --split history`。四个实测扩展分别指定 `--track asteroid --split holdout`、`--track satellites --split test`、`--track binary --split test`、`--track kepler_eb --split holdout`。每次选一个新的试次目录。下列命令使用本地程序作答，不调用模型。用 `coin` 替换 `science` 可获得固定随机或固定时相对照。

```powershell
python bench.py baseline --method science --run runs/replay01
python bench.py baseline --method science --questions history/blind/questions.jsonl --run history/runs/replay01
python bench.py baseline --method science --questions reference/blind/questions.jsonl --run reference/runs/replay01
python knowledge_bench.py baseline --method rules --run knowledge/runs/replay01
python -m unittest discover -s tests -q
```

## 导入与补测

已将模型的逐题答案存入 `incoming/answers.jsonl` 时，按原始题面计分。配套原始目录可放原始请求、原回复、工具调用与返回、服务错误、用时、环境及采样设置。评分器按字节保留整个目录。不要把凭据写入轨迹。仅有答案时可省略 --raw-dir，run.json 将明确记录轨迹未提供。

```powershell
python bench.py score --questions blind/test_19017.jsonl --answers incoming/answers.jsonl --raw-dir incoming/raw --run runs/eval01
python attempt.py runs/eval01
python attempt.py runs/eval01 --retry-out blind/missing_19017.jsonl
python bench.py score --questions blind/missing_19017.jsonl --answers incoming/retry.jsonl --raw-dir incoming/retry_raw --run runs/eval01_retry --parent runs/eval01
```

知识用 knowledge_bench.py 的相同子命令，试卷、答案和试次各置于 knowledge 下。attempt.py 默认只提取漏答和格式错误的题目，无待补测题会停止。整卷需重试时使用 --states all。--parent 必须指向首试，首试文件摘要、题面及当前评分版本须匹配。首试和补测独立保存，不能挑两次中较高的成绩拼接。

| 文件 | 内容 |
|---|---|
| inputs.jsonl、answers.jsonl | 本次试题及答案原文 |
| trace.jsonl、errors.jsonl | 内置程序逐题调用、返回、错误和时间。导入外部结果时对应 raw 子目录 |
| by_item.jsonl | 逐题状态、得分、误差和分组 |
| summary.json | 分任务、来源与分层的报告 |
| run.json | 首试或补测、开始结束时间、代码和文件 SHA-256、错误与终态 |

全卷拒收重复键、重复 ID、表外 ID、非法 JSON、非有限数及被改写的题面，保留失败提交。单题字段错误计 invalid。漏答计 missing。严格命中率分母是全卷题数，弃答、漏答和非法答案均不命中。同时报告有效覆盖率、作答内成绩、净效用。具体指标、去重与争议见 [DATA_CARD.md](DATA_CARD.md)、[证据与分歧](evidence/ambiguities.md)、[知识卷](knowledge/README.md)。

## 资料核验

[原件目录](evidence/sources.jsonl) 按文件给出来源、许可边界、查阅时间、下载地址与 SHA-256。各题证据保留页码、行号、记录编号或曲线成员名。知识的原件目录和题目依据独立保存在 [knowledge/private](knowledge/private)。研究工作区 .work 包含有限制的查阅件，不转发。原件的许可与使用条件见[下载与复现](下载与复现.md)。

```powershell
python -m research.registry verify --scope archive
python -m research.registry verify
python -m research.registry restore --family PHEMU85
```

最后一条只在缺原件且需要核验原表时使用，会联网按登记的公开 URL 取回缺件。响应变化时保留 .part 并报错，不会覆盖所依版本。重新取回的 CDS 表若仅动态页眉变化，单列 table_same_bytes_differ，保留完整字节和数值区两种哈希。完整检索与取舍见 [研究记录](research/SEARCH.md)。

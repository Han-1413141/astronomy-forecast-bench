# 天象预报与历算 AI 基准集

**2024 年 8 月 4 日中午，萨拉热窝附近的一组观测者计划在日落后寻找新月。到了晚上，他们看见月牙了吗？**

这是[新月观测卷](blind/questions.jsonl)的第一题。模型知道观测地点和日期，看不到当晚的实况天气。它只需回答「看见」或「没看见」。只要观测组用肉眼或目视光学设备看到了月牙，就算看见。评分以这次观测的实际记录为准。

另一些题要 AI 判断哪些观测站记录到了小行星掩星、预报食双星的主食中心时刻，或判读古代文献中的天象记录。每类任务单独报告成绩。

**[下载不含答案的试卷](https://github.com/Han-1413141/astro-calendar/releases/download/v1.0.0/astro-calendar-v1.0.0-blind.zip) · [下载完整研究包](https://github.com/Han-1413141/astro-calendar/releases/download/v1.0.0/astro-calendar-v1.0.0-full.zip) · [发布页与校验值](https://github.com/Han-1413141/astro-calendar/releases/tag/v1.0.0) · [使用与署名](下载与复现.md)**

## 选一份试卷

| 任务 | 题量 | 怎么核对 |
| --- | ---: | --- |
| [天象预报](DATA_CARD.md) | 11,132 | 按观测报告、测光记录等比对结果或时间，样本来自 8,005 个事件或对象组 |
| [历史天象判读](history/blind/questions.jsonl) | 41 | 查原始史料，核对观测记录 |
| [日食计算](reference/blind/questions.jsonl) | 60 | 用参考历表核对计算结果 |
| [日本古历校勘](koyomi/) | 74 | 核对当年官方采用的历日 |
| [专业知识](knowledge/README.md) | 151 | 按题目指定的文献和规则判分 |

## 怎样开始

把不含答案的试卷交给模型，完整研究包留给评测者。比如第一题只需交一行 JSON，其中 `id` 沿用原题号，`seen` 填 `true` 或 `false`。换一题请另开会话。

想自己出卷、判分或复现程序成绩，请先解压完整研究包。仓库里的[运行指南](评测指南.md)列出了各类题的文件路径、命令和交卷格式。现有成绩均来自离线程序。

[各卷结果](交接.md) · [数据卡](DATA_CARD.md) · [原始资料目录](evidence/sources.jsonl) · [研究记录](research/SEARCH.md) · [五术 AI 基准集总目录](https://github.com/Han-1413141/five-arts-bench)

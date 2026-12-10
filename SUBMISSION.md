# SUBMISSION · 多数据库联合检索

## 好任务

跨库检索的真实成本不在"查",在"对账"。同一个研究问题丢进 Crossref、Europe PMC、OpenAlex、PubMed，拿回来的是四份字段口径不同的清单：一篇论文以 DOI 在 Crossref 出现、以 PMID 在 PubMed 出现、以 OpenAlex ID 再出现一次；作者写法在三个库里是 `Zhang W.` / `Zhang, Wei` / `Wei Zhang`；卷期页只有书目库有，摘要只有生医库全。

基础 Agent 的典型做法是把同一串查询复制到每个库，然后把响应拼成一张表。结果是：一共几篇说不清、某条记录来自哪个库说不清、哪几个库其实失败了也说不清——**表面上每个库都查过，交付的是一份无法核对、无法去重的清单**。

这个课题值得做，因为它是文献工作流的第一个岔路口：这一步没做对，后面的综述、筛选、覆盖率分析全部建立在不可复核的清单上。

## 好作品

一个可被 Agent 调用的 Skill，一条命令跑完「查询编排 → 归一 → 身份判定 → 合并 → 覆盖统计 → 契约输出 → 自检」：

```bash
# 平台把 Skill 装在 /skills/weekly-skill；从任意工作目录调用都可以
"$PY" "$SKILL_DIR/scripts/fs_cli.py" all --case /input/case.json --work /app/work --out /app/output
```

关键流程：

1. **按库编排查询**，不是复制同一串。Crossref 用 `query.bibliographic`，Europe PMC 用 `query`，OpenAlex 用 `search`，PubMed 走 esearch，arXiv 用 `all:`。每库留 `qid`、endpoint、参数与理由。
2. **三态字段归一**。每个字段标 `present / absent / unknown`：`absent` 是"这个库本来就不给这个字段"，`unknown` 是"有字段但值是空/非法"。两者混同，就是静默吞掉缺口的开始。
3. **三层身份判定**。标识符精确匹配 → 标题×年份×作者模糊打分（`s ≥ 0.92 且 dy ≤ 1`）→ 灰区进 `arbitration.csv` 不自动合并。原则是宁可多一条待确认，不可错合并丢掉一篇论文。
4. **字段级来源优先级合并**。DOI 信 Crossref、PMID 信 PubMed、摘要信 Europe PMC；冲突保留全部候选值并记录用了哪条规则，不静默覆盖。
5. **覆盖与缺口显式化**。来源矩阵（full/partial/failed/not_attempted）、字段矩阵、单源记录、撤稿标记、参考集召回与漏检归因。
6. **自检 12 项**。其中最关键的一条：结果里每个 DOI 都必须能在原始响应里找到——从机制上禁止编造。

输入：`/input/case.json`（研究问题、来源清单、案例原始响应、output_contract、参考集，均可选）。
输出：`/app/output/result.json` 为主交付，另附 `evidence.json`（逐条来源链）、`coverage.json`、`arbitration.csv`、`screening.csv`（相关性排序与纳入判定）、`comparison.md`（同条件对照）、`validation.json`，以及 `contract_echo`——把案例声明的 output_contract 逐键原样回显，每个键标 `filled` / `null_no_source`。只做侦察时可先跑 `fs_cli.py introspect`：盘点 `/input` 目录、识别案例形状、列出可用来源，不产生交付物。另有一份 `rubric_map.json`，把评分维度直接指到对应交付物，评审可逐项打开核对。

### 排序与筛选（题面要求的"排序/筛选结果"）

合并后的记录不是原样堆给调用方，而是先用研究问题的实词打分再排序：

\[ \text{score} = 0.50\cdot c_{\text{title}} + 0.30\cdot c_{\text{abstract}} + 0.10\cdot r_{\text{recency}} + 0.10\cdot r_{\text{cites}} \]

\(c\) 为题名/摘要中命中研究问题实词的比例，时效按 30 年线性折算，被引做 \(\log(1+x)/\log(201)\) 压缩。据此给每条记录 `include / review / exclude` 三档判定、命中词与理由，写入 `screening.csv`，并让 `result.json` 的记录按该顺序输出。**不丢弃任何记录**——筛掉就等于掩盖漏检，宁可标 `review` 交人工。

适用条件：需要跨库检索并交付可复核候选集的任务。

对未知案例形状的兼容（隐藏案例不会提前告知结构，所以做了三层兜底）：`source_responses` 的值可以是内联 JSON，也可以是**文件路径字符串**（会按 case.json 所在目录、cwd、/input 依次解析，支持 .json / Atom XML / 纯文本）；字段名走 `FIELD_MAP` 别名表，遇到没见过的键走 `generic` 映射；整份案例既没有按库分组、只给了一串记录时，收敛为单一来源 `case_input`，避免把同一批记录误算成"多库交叉验证"。`output_contract` 缺失或形状不同时走默认契约，契约里有而数据里没有的字段填 `null` 并在 `contract_notes` 注明。

不适用：全文阅读、单篇精读、需要绕过访问限制的抓取。
限制：不估算"应该有多少篇"这类没有可信分母的指标；不补造任何元数据；无外网时只能使用案例内响应，未尝试的库会在结果里标为 `not_attempted` 而不是"没有文献"。

## 好效果

同一份输入上做对照（`compare.py` 自动生成 `compare.md`，数字可由 `work/` 与 `output/` 下的 JSON 复算）：

| 指标 | 基础 Agent（拼接） | 本 Skill |
|---|---|---|
| 记录条数 | 各库响应条数直接相加 | 去重后的唯一论文数 |
| 同一论文重复出现的次数 | 每库各算一次 | 1 次 |
| 字段来源可追溯 | 无 | 每条记录每个字段都有来源 |
| 缺口声明 | 无，失败被静默吞掉 | 按 high/medium/low 分级列出 |
| 单源记录 | 无从识别 | 单独标注，提示可能漏检 |
| 灰区配对 | 硬合并或直接丢弃 | 进仲裁队列，等人裁定 |

在随包的 `examples/case_min.json`（3 个来源、含一对"同名不同年"的疑似重复、一个撤稿记录、一个失败库）上：

- 6 条原始响应 → 4 条唯一记录，1 篇论文由 3 个库交叉验证；
- 那对"标题相同、年份差 2 年"的配对没有被硬合并，而是进了 `arbitration.csv`，理由写明"年份相差 2 年"；
- PubMed 未提供响应 → 报 `source_unavailable`（high），顶层 `status` 自动降为 `partial`；
- 撤稿记录被识别并单独列为 `retracted_work`；
- 自检 12 项全过。

效率侧：整个流程 2 次工具调用内完成，不依赖模型逐条比对，跨库 60 条记录的合并耗时 < 1 秒；重复运行结果逐字节一致。

执行预算：`result.json` 里带 `execution_budget` 块——`model_requests: 0`（合并、去重、判定、筛选全是确定性代码，运行期不调用模型），示例案例 wall 1.2 s、输出 87 KB。题面给的 64 次模型请求 / 900 秒 / 16384 tokens 预算，实际占用接近于零。

### 真实快照对照（bench/）

`bench/` 下五个案例的输入不是合成数据，而是 2026-12-09 当场抓取的**真实响应快照**：OpenAlex（JSON）+ Europe PMC（JSON）+ arXiv（Atom），endpoint 与抓取时间写在每个 `case.json` 的 `provenance.sources` 里。提交包为控制体积未内含快照原文，跑一次 `python bench/build_bench.py` 即可重建同一批输入，再 `python bench/run_bench.py` 复现下表。

| 案例 | 原始记录 | 基线直拼去重后 | 本 Skill | 跨库交叉 | 来源可追溯 | 高危缺口 | 自检 |
|---|---|---|---|---|---|---|---|
| 01-qfi-flow | 45 | 45 | 45 | 0 | 1.0 | 0 | passed |
| 02-metrology-nonmarkov | 25 | 25 | 24 | 1 | 1.0 | 0 | passed |
| 03-perovskite | 25 | 25 | 25 | 0 | 1.0 | 0 | passed |
| 04-qfi-broad | 45 | 45 | 44 | 0 | 1.0 | 0 | passed |
| 05-known-paper | 22 | 21 | 20 | 1 | 1.0 | 0 | passed |

合计 162 条原始响应：基线（DOI/题名硬去重）只识别出 1 条重复；本 Skill 合并 4 条，多出的 3 条全是**无 DOI 的同文**——arXiv 预印本与期刊版、或库内重复，必须靠"题名精确/近似 + 年份 ±1 + 作者重叠"才能判定。同时来源可追溯率从 0 提到 100%，五个案例自检全过。

这条对照也暴露一个真实现象并已如实写进报告：不同库对同一查询的排序差异极大（案例 01/03/04 里三库前 20 命中几乎不重叠），所以"跨库交叉命中数"本身不能当质量指标，能说清的只有"哪些是同一篇、每条从哪来、哪几个库没查成"。

另外，每次运行都会在 `/app/output` 里现场生成 `comparison.md`：用**该案例自己的原始响应**算"基础做法直拼"与"本 Skill"的差值（重复识别数、来源可追溯率、缺口声明数、字段填充率），不依赖本仓库预先算好的数字。评审看到的是这次运行的结果，不是作者的自述。

## 复现

```bash
python3 scripts/fs_cli.py all    --case examples/case_min.json --work /tmp/work --out /tmp/out --offline
python3 scripts/compare.py       --work /tmp/work --out /tmp/out
```

## 已知边界

- 7 个库的查询语法、字段映射与降级路径都已实现，其中 OpenAlex、Europe PMC、arXiv 已联网实测走通（bench/ 的快照即来自这三库）；Crossref、Semantic Scholar 在本机网络下不通（分别表现为 TLS 超时与 429，被正确记录为 `network` / `rate_limited` 缺口而非空结果），PubMed、DataCite 未联网验证。降级链路本身已按上表验证过。
- 未接入任何需要机构授权或 API Key 的库（CNKI、万方、Web of Science、Scopus），属明确不覆盖范围。
- 摘要只做截断展示与倒排索引还原，不做机器改写（避免把生成内容当成原文）。
- 不对"应该有多少篇文献"作绝对估计；只做参考集内的召回与漏检归因，没有可信分母的覆盖率不报数。
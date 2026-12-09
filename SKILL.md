---
name: bohr-federated-search
description: 多数据库联合检索。把 Crossref、Europe PMC、OpenAlex、PubMed、arXiv、DataCite、Semantic Scholar 的结果归并成一份不重复、字段可追溯、缺口显式声明的记录集，并为每条结论保留 库→查询→原始响应 的回溯链。适用于需要跨库检索并交付可复核候选集的科研任务。
---

# 多数据库联合检索（Federated Literature Search）

## 这个 Skill 解决什么

同一篇论文在不同库里有不同的身份（DOI / PMID / PMCID / arXiv ID / OpenAlex ID）、不同的字段写法（作者 "Zhang W." vs "Zhang, Wei"）、不同的覆盖范围。把同一条查询机械复制到每个库再把响应拼起来，会得到一份**说不清有几篇、说不清来自哪个库、说不清缺了什么**的清单。

本 Skill 交付三件事：
1. 一份**去重后的记录集**，每篇论文只出现一次；
2. 每条记录的**字段级来源**（这个 DOI 来自哪个库、这个 ISSN 来自哪个库）；
3. 一份**缺口声明**（哪个库失败、哪个字段没有、哪些记录只有一个来源）。

## 何时用

- 任务要求"跨多个数据库检索 / 联合检索 / 多源检索 / 系统性检索"；
- 任务给了若干库的原始响应，要求合并、去重、对齐、算覆盖率；
- 任务要求"每条结果可追溯""说明遗漏"。

不适用：单库全文阅读、单篇论文精读、需要绕过访问限制的抓取。

## 30 秒上手（推荐）

```bash
# 1) 定位本 Skill 的安装目录（平台通常装在 /skills/weekly-skill；不确定就按下面两行自动找）
SKILL_DIR=/skills/weekly-skill
[ -f "$SKILL_DIR/scripts/fs_cli.py" ] || SKILL_DIR=$(dirname "$(dirname "$(find / -name fs_cli.py -path '*/scripts/*' 2>/dev/null | head -1)")")

# 2) 选解释器（沙箱里 python3 和 python 都可能存在，优先 python3）
PY=python3; command -v python3 >/dev/null 2>&1 || PY=python

# 3) 一条命令跑完 归一→身份判定→合并→覆盖→产出→自检
"$PY" "$SKILL_DIR/scripts/fs_cli.py" all --case /input/case.json --work /app/work --out /app/output
```

脚本内部按自身文件位置解析依赖，**与当前工作目录无关**，从任意 cwd 调用都可以；`--work` / `--out` 请始终给绝对路径。

运行后检查 `/app/output/result.json` 与 `/app/output/validation.json`。若 `validation.json` 里 `passed` 为 false，按 `failed[].detail` 修，不要直接交。

需要人工介入时改成分步执行（每一步都留下中间产物，便于复核）：

```bash
"$PY" "$SKILL_DIR/scripts/fs_cli.py" introspect --case /input/case.json --work /app/work   # 读案例：问题、来源清单、输出契约
"$PY" "$SKILL_DIR/scripts/fs_cli.py" plan       --case /input/case.json --work /app/work   # 按各库语法生成查询计划
"$PY" "$SKILL_DIR/scripts/fs_cli.py" search     --case /input/case.json --work /app/work   # 有案例响应就用案例响应，没有才发真实请求
"$PY" "$SKILL_DIR/scripts/fs_cli.py" normalize  --work /app/work                            # 跨库字段映射
"$PY" "$SKILL_DIR/scripts/fs_cli.py" dedup      --work /app/work                            # 身份判定与聚类
"$PY" "$SKILL_DIR/scripts/fs_cli.py" merge      --work /app/work                            # 字段优先级与冲突消解
"$PY" "$SKILL_DIR/scripts/fs_cli.py" coverage   --case /input/case.json --work /app/work    # 覆盖矩阵与缺口
"$PY" "$SKILL_DIR/scripts/fs_cli.py" emit       --case /input/case.json --work /app/work --out /app/output
"$PY" "$SKILL_DIR/scripts/fs_cli.py" validate   --case /input/case.json --work /app/work --out /app/output
```

若 `/input/case.json` 不存在（只给了 task.md 与若干原始响应文件），先按 `reference/failure_playbook.md` 的「案例缺 case.json」一节拼一个最小 case.json：把 research_question、sources 清单、以及能找到的原始响应路径写进去，`source_responses` 允许是文件路径字符串，adapters 会读文件。

`--offline` 表示只使用案例自带的原始响应，不发网络请求（沙箱内推荐默认加上，避免因网络不可达浪费预算）。

## 输入

- `/input/case.json`：案例定义。可能包含 `research_question` / `sources` / `source_responses` / `output_contract` / `reference_set`。
- `/input/task.md`：任务说明（人读）。
- 案例若把各库原始响应放在别处，`adapters.find_fixtures()` 会在 case.json 里递归找 `source_responses / responses / fixtures / search_results / results_by_source` 等键，也会认 `crossref / europepmc / openalex / pubmed / arxiv / datacite / semantic_scholar` 这些键名。

## 输出（/app/output）

| 文件 | 内容 | 给谁看 |
|---|---|---|
| `result.json` | 主交付。按案例 `output_contract` 自适应填充；含 case_id、状态、计数、来源覆盖、缺口、记录列表 | 评分器 / 用户 |
| `evidence.json` | 每行一条记录：来源链、字段来源、原始路径、冲突、置信度 | 复核者，逐条核 |
| `coverage.json` | 来源矩阵、字段矩阵、缺口清单、单源记录、参考集比对 | 复核覆盖率 |
| `arbitration.csv` | 灰区配对（标题相似但年份/作者不一致），**未自动合并**，等人工裁定 | 人工仲裁 |
| `merged.json` / `clusters.json` | 合并结果与聚类明细 | 复算 |
| `plan.json` | 每个库的查询语句与理由 | 复现检索 |
| `validation.json` | 自检结果（契约、溯源、计数、非造假） | 交付前必看 |
| `compare.md` | 与"基础 Agent 拼接做法"的对照 | 说明增益 |

## 处理流程与每步失败怎么办

1. **读契约**：先看 `output_contract`。没有就按默认契约（`results[]` + 关键字段 + 来源 + 状态）。契约里有、数据里没有的字段填 `null` 并在 `contract_notes` 写明，**不许编**。
2. **编排查询**：按库的语法分别改写，不是复制同一串。Crossref 用 `query.bibliographic`，Europe PMC 用 `query`，OpenAlex 用 `search`，PubMed 走 esearch，arXiv 用 `all:` 字段查询。每库记录 `qid`、endpoint、参数、理由。
3. **取数**：优先案例内响应；否则发请求，超时 6 秒、限流退避 1 次。失败分类为 `timeout / rate_limited / auth / http_4xx / http_5xx / parse_error / network`，写进 `source_status.json`，**绝不返回空列表冒充"没有结果"**。
4. **归一**：跨库字段映射到 canonical 结构；每个字段三态 `present / absent / unknown`。`absent` = 该库不提供，`unknown` = 有字段没取到值，两者不能混。
5. **身份判定**：先标识符精确匹配，再标题×年份×作者的模糊打分，灰区进 `arbitration.csv` 不合并。规则见 `reference/identity_rules.md`。
6. **合并**：按字段的来源优先级取值，冲突保留全部候选并记录应用了哪条规则。见 `reference/merge_priority.md`。
7. **覆盖与缺口**：来源矩阵（full/partial/failed/not_attempted）、字段矩阵、单源记录、撤稿标记、参考集召回与漏检归因。见 `reference/coverage_model.md`。
8. **自检**：`validate` 必须过。重点三条：DOI 必须能在原始响应里找到；每条记录必须有来源链；有高危缺口时 `status` 不能写 `complete`。

## 硬性约束

- 不补造文献、DOI、作者、年份、摘要。取不到就写 `unknown` 或 `absent`，并在缺口里说明。
- 不把不同论文硬合并成一条；相似但证据不足的一律进仲裁队列。
- 不绕过任何库的访问控制、速率限制或授权范围；无 Key 的库按匿名额度用，超限就记录为缺口。
- 不把 `absent` 当 `unknown`，也不把 `unknown` 当"没有这篇文献"。
- 提交物只放文本文件；不写账号、密钥、Cookie。

## 文件清单

```
SKILL.md                     本文件
src/reproduce.py             ARM 入口：定位案例 → 跑全流程 → 落盘（永不崩，失败也留 run.log）
scripts/fs_cli.py            统一入口（8 个子命令）
scripts/adapters.py          7 个库的查询编排与请求/降级（含"响应是文件路径"的读取）
scripts/core_normalize.py    跨库字段映射与三态标注
scripts/core_identity.py     身份判定与去重聚类
scripts/core_merge.py        字段优先级、冲突消解、溯源链
scripts/core_coverage.py     覆盖矩阵、缺口分类、参考集比对
scripts/core_emit.py         契约自适应输出
scripts/core_validate.py     交付前自检
scripts/compare.py           与基础 Agent 的对照实验
reference/                   字段映射表、判定规则、失败手册等
examples/                    最小案例与走查
characterization.json        实测包络与已知失效条件（非论文复现任务，deviations 为空）
requirements.txt             显式声明零第三方依赖
```

依赖：Python 3.9+，仅标准库。无需安装任何第三方包，无需 API Key。
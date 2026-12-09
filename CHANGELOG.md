# CHANGELOG

## 1.0 — 2026-12

首个可用版本。

- 7 个来源的查询编排：Crossref、Europe PMC、OpenAlex、PubMed、arXiv、DataCite、Semantic Scholar；按库语法改写，不复制同一串查询。
- 三态字段归一：`present / absent / unknown`，区分"库不提供"与"有字段没取到值"。
- 三层身份判定：标识符精确匹配 → 标题×年份×作者模糊打分 → 灰区仲裁（不自动合并）。
- 字段级来源优先级合并，冲突保留全部候选值。
- 覆盖统计：来源矩阵、字段矩阵、单源记录、撤稿标记、参考集召回与漏检归因。
- 契约自适应输出：按案例 `output_contract` 生成 `result.json`，无法映射的字段置 null 并写明。
- 交付前自检 12 项，含"DOI 必须能在原始响应里找到"的反造假检查。
- 与基础 Agent 拼接做法的对照实验（`compare.py`）。
- 未知形状案例兜底：递归识别记录列表、`generic` 字段映射。
- 已验证：Python 3.13 本地跑通；OpenAlex 真实请求可用；Crossref / Europe PMC 在受限网络下正确降级为 `network` 缺口。

### 已知限制

- 未接入需授权的库（Web of Science、Scopus、CNKI、万方）。
- 不做全文下载与正文抽取。
- 覆盖率只在"来源×字段"维度上报，不估算不可见库的召回。
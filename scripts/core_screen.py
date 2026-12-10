"""相关性打分与筛选：把"检索回来的记录"变成"可排序、可解释的候选集"。

题面要求交付的不只是合并后的清单，还包括"排序/筛选结果"。基础 Agent 通常只给一堆
条目，没有排序依据，也没有纳入/待核/排除的判断。本模块用确定性规则补上这一层：

  score = 0.50 * 题名词覆盖 + 0.30 * 摘要词覆盖 + 0.10 * 时效 + 0.10 * 被引强度

词覆盖按"研究问题的实词"计；时效以 30 年为半衰窗口线性折算；被引强度做 log 压缩。
三项都可从记录本身复算，不依赖模型判断，也不引入案例外的信息。

筛选分三档，但**不丢弃任何记录**（避免用"筛掉"掩盖漏检）：
  include  直接进入候选集
  review   信息不足，需人工/下一步确认（例如只有题名、无摘要）
  exclude  明显离题（题名词覆盖为 0 且无可核验标识符）
"""
from __future__ import annotations

import math
import re

STOP = set("""
a an the of and or in on for to with by from at as is are was were be been being
this that these those we our their its it they them using used use based via towards
toward into within without between among under over more most less least than then
thus therefore however also such can may might must not no non new novel study studies
approach method methods results result analysis paper article review system systems
data model models framework frameworks task tasks problem problems way ways
""".split())

CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
LATIN_RE = re.compile(r"[a-z0-9][a-z0-9\-]{2,}")


def tokens(text):
    text = (text or "").lower()
    out = [t for t in LATIN_RE.findall(text) if t not in STOP]
    for seg in CJK_RE.findall(text):
        if len(seg) == 1:
            out.append(seg)
        else:
            out.extend(seg[i:i + 2] for i in range(len(seg) - 1))
    return out


def query_terms(question, extra=""):
    out = []
    for t in tokens(question) + tokens(extra):
        if t not in out:
            out.append(t)
    return out[:60]


def coverage(terms, text):
    if not terms:
        return 0.0
    blob = (text or "").lower()
    if not blob:
        return 0.0
    return sum(1 for t in terms if t in blob) / float(len(terms))


def matched_terms(terms, text):
    blob = (text or "").lower()
    return [t for t in terms if t in blob]


def _field(rec, name):
    return (rec.get("fields", {}).get(name) or {}).get("value")


def _year(rec):
    v = _field(rec, "year")
    m = re.search(r"(19|20)\d{2}", str(v or ""))
    return int(m.group(0)) if m else None


def _cites(rec):
    for k in ("citations", "cited_by", "citation_count", "cited_by_count"):
        v = _field(rec, k)
        try:
            return int(v)
        except (TypeError, ValueError):
            continue
    return 0


def score_one(rec, terms, current_year):
    title = _field(rec, "title") or ""
    abstract = _field(rec, "abstract") or ""
    t_cov = coverage(terms, title)
    a_cov = coverage(terms, abstract)
    year = _year(rec)
    recency = 0.0 if not year else max(0.0, min(1.0, 1.0 - (current_year - year) / 30.0))
    cites = _cites(rec)
    c_norm = min(1.0, math.log1p(cites) / math.log1p(200)) if cites > 0 else 0.0
    score = 0.50 * t_cov + 0.30 * a_cov + 0.10 * recency + 0.10 * c_norm
    has_id = any(_field(rec, k) for k in ("doi", "pmid", "pmcid", "arxiv_id", "openalex_id"))
    if t_cov >= 0.34 or (t_cov >= 0.20 and a_cov >= 0.15) or score >= 0.30:
        decision = "include"
    elif score >= 0.12 or has_id:
        decision = "review"
    else:
        decision = "exclude"
    if decision == "exclude":
        reason = "题名与摘要均未命中研究问题实词，且无可核验标识符"
    elif decision == "review":
        reason = ("缺摘要，仅题名可比对" if not abstract else "命中偏弱，需人工确认相关性")
    else:
        reason = "题名/摘要命中研究问题实词"
    return {
        "score": round(score, 4),
        "title_coverage": round(t_cov, 4),
        "abstract_coverage": round(a_cov, 4),
        "recency": round(recency, 4),
        "citation_strength": round(c_norm, 4),
        "matched_terms": matched_terms(terms, title + " " + abstract)[:12],
        "decision": decision,
        "reason": reason,
    }


def screen(merged, question, current_year=2026, extra_terms=""):
    terms = query_terms(question, extra_terms)
    rows = []
    for rec in merged:
        s = score_one(rec, terms, current_year)
        rows.append({
            "merged_id": rec["merged_id"],
            "title": (_field(rec, "title") or "")[:160],
            "year": _year(rec),
            "n_sources": rec.get("n_sources", 0),
            "score": s["score"],
            "title_coverage": s["title_coverage"],
            "abstract_coverage": s["abstract_coverage"],
            "matched_terms": s["matched_terms"],
            "decision": s["decision"],
            "reason": s["reason"],
        })
    rows.sort(key=lambda r: (-r["score"], -r["n_sources"], r["merged_id"]))
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    counts = {k: sum(1 for r in rows if r["decision"] == k)
              for k in ("include", "review", "exclude")}
    return {
        "question": question,
        "terms": terms,
        "policy": "score=0.50*题名词覆盖+0.30*摘要词覆盖+0.10*时效+0.10*被引强度；不丢弃记录，只标注 include/review/exclude",
        "n_records": len(rows),
        "counts": counts,
        "ranking": rows,
        "terms_note": "实词由研究问题切分，去掉通用停用词；中文按二字窗口切分",
    }


def write_csv(path, screening):
    cols = ["rank", "merged_id", "year", "n_sources", "score",
            "title_coverage", "abstract_coverage", "decision", "matched_terms", "title"]
    lines = [",".join(cols)]
    for r in screening["ranking"]:
        vals = []
        for c in cols:
            v = r.get(c)
            if isinstance(v, list):
                v = "|".join(v)
            s = "" if v is None else str(v)
            if any(ch in s for ch in ',"\n'):
                s = '"' + s.replace('"', '""') + '"'
            vals.append(s)
        lines.append(",".join(vals))
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

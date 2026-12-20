"""每個工作階段獨立建立 FTS5；中文以雙字詞索引並回查原文，另提供混合語意檢索。"""
import os
import re
import sqlite3

_LOCAL_MODEL = None

CONCEPT_GROUPS = (
    ("scope 1", "範疇一", "直接排放", "直接溫室氣體", "direct emissions", "鍋爐", "燃料燃燒", "fuel combustion"),
    ("scope 2", "範疇二", "間接排放", "外購電力", "purchased electricity", "market-based", "市場法", "地點法", "location-based", "再生能源憑證", "綠電"),
    ("scope 3", "範疇三", "價值鏈", "value chain", "upstream", "downstream"),
    ("報導期間", "報導週期", "編製頻率", "每年", "年度", "reporting period", "annual cycle", "reporting cycle", "annually"),
    ("確信", "查驗", "有限保證", "合理保證", "第三方", "assurance", "verification", "limited verification", "reasonable assurance"),
    ("重大主題", "重大性", "衝擊", "materiality", "material topics", "impact"),
    ("基準年", "重算", "base year", "recalculation", "restatement"),
    ("治理", "董事會", "監督", "governance", "board", "oversight"),
    ("減量目標", "淨零", "net zero", "sbti", "target", "emission reduction"),
    ("氣候風險", "財務影響", "climate risk", "ifrs s2", "tcfd"),
)

_NEGATION_RE = re.compile(r"尚未|未導入|未取得|沒有|並無|不適用|not yet|no assurance|without|did not")
_OTHER_CO_RE = re.compile(r"供應商|客戶|他社|甲公司|乙公司|supplier|vendor|customer")
_HISTORICAL_RE = re.compile(r"曾試辦|當時|過往|2020|2021|2022|pilot|historical|previously")
_DISTRACTOR_RE = re.compile(r"配分|總成績|教材答案|考題|童話|故事|grade|exam|quiz")


def tokens(text):
    result = []
    for word in re.findall(r"[\u3400-\u9fff]+|[a-z0-9]+", text.lower()):
        if "\u3400" <= word[0] <= "\u9fff":
            result.extend(word)
            result.extend(word[i:i+2] for i in range(len(word)-1))
        else:
            result.append(word)
    return result


def build(rows):
    db = sqlite3.connect(":memory:", check_same_thread=False)
    db.execute("CREATE VIRTUAL TABLE passages USING fts5(location UNINDEXED, body UNINDEXED, terms)")
    db.executemany("INSERT INTO passages VALUES(?,?,?)",
                   ((loc, text, " ".join(dict.fromkeys(tokens(text)))) for loc, text in rows))
    return db


def search(db, phrase):
    terms = list(dict.fromkeys(tokens(phrase[:120])))
    if not terms or len(phrase) > 120:
        return []
    query = " AND ".join(terms)
    return db.execute("SELECT location, body FROM passages WHERE passages MATCH ? "
                      "AND instr(lower(body), lower(?)) > 0 ORDER BY rank LIMIT 20",
                      (query, phrase)).fetchall()


def context_flags(text):
    flags = []
    if _NEGATION_RE.search(text):
        flags.append("含否定語境")
    if _OTHER_CO_RE.search(text):
        flags.append("可能指他社／供應商")
    if _HISTORICAL_RE.search(text):
        flags.append("含歷史或試辦時點")
    if _DISTRACTOR_RE.search(text):
        flags.append("疑似教材／無關干擾")
    return flags


def _expand_concepts(phrase):
    lowered = phrase.lower()
    expanded = set(tokens(phrase[:120]))
    matched_groups = []
    for group in CONCEPT_GROUPS:
        if any(term in lowered for term in group):
            matched_groups.append(group)
            for term in group:
                expanded.update(tokens(term))
    return expanded, matched_groups


def _local_embedder():
    global _LOCAL_MODEL
    if os.environ.get("SEMANTIC_LOCAL_MODEL") != "1":
        return None
    if _LOCAL_MODEL is None:
        try:
            from fastembed import TextEmbedding
            _LOCAL_MODEL = TextEmbedding("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
        except Exception:
            _LOCAL_MODEL = False
    return _LOCAL_MODEL or None


def hybrid_search(db, phrase, *, limit=10, use_local_model=None):
    phrase = (phrase or "").strip()[:120]
    if not phrase:
        return []
    exact_hits = {(loc, body) for loc, body in search(db, phrase)}
    expanded_terms, matched_groups = _expand_concepts(phrase)
    rows = db.execute("SELECT location, body FROM passages").fetchall()
    if not rows:
        return []

    embedder = _local_embedder() if use_local_model is None else (use_local_model or None)
    sem_scores = {}
    if embedder is not None:
        try:
            import numpy as np
            q_vec = next(iter(embedder.embed([phrase])))
            q_norm = q_vec / (np.linalg.norm(q_vec) + 1e-12)
            p_vecs = list(embedder.embed([b for _, b in rows]))
            p_mat = np.vstack(p_vecs)
            p_mat = p_mat / (np.linalg.norm(p_mat, axis=1, keepdims=True) + 1e-12)
            for idx, sim in enumerate(p_mat @ q_norm):
                sem_scores[idx] = float(sim)
        except Exception:
            sem_scores = {}

    scored = []
    query_terms = set(tokens(phrase))
    for idx, (loc, body) in enumerate(rows):
        lowered = body.lower()
        body_terms = set(tokens(body))
        is_exact = (loc, body) in exact_hits
        direct_overlap = len(query_terms & body_terms) / max(len(query_terms), 1) if query_terms else 0.0
        expanded_overlap = len(expanded_terms & body_terms) / max(len(expanded_terms), 1) if expanded_terms else 0.0
        group_hits = sum(1 for g in matched_groups if any(t in lowered for t in g))
        concept_score = min(1.0, group_hits * 0.25 + direct_overlap * 0.45 + expanded_overlap * 0.45)
        sem_score = sem_scores.get(idx, 0.0)
        flags = context_flags(body)
        penalty = 0.25 if "疑似教材／無關干擾" in flags else 0.0
        if "含否定語境" in flags or "可能指他社／供應商" in flags:
            penalty += 0.12

        if sem_scores:
            score = (1.0 if is_exact else 0.0) * 0.4 + sem_score * 0.45 + concept_score * 0.15 - penalty
            method = "exact" if is_exact else "semantic+hybrid"
        else:
            score = (1.0 if is_exact else 0.0) * 0.5 + concept_score * 0.5 - penalty
            method = "exact" if is_exact else "hybrid"

        if is_exact or concept_score >= 0.14 or sem_score >= 0.38:
            scored.append({
                "location": loc,
                "body": body,
                "score": round(score, 4),
                "method": method,
                "flags": flags,
            })
    scored.sort(key=lambda item: item["score"], reverse=True)
    return scored[:limit]

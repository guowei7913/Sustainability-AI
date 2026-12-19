"""每個工作階段獨立建立 FTS5；中文以雙字詞索引並回查原文。"""
import re
import sqlite3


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

"""基準資料隨 Git 發行，來源檢查只寫入工作階段的觀測紀錄。"""
import json
from datetime import datetime, timezone
from pathlib import Path

from .worker import run


def sources():
    return json.loads(Path(__file__).with_name("baseline.json").read_text("utf-8"))


def check(record, cache, fetcher=run):
    url = record["url"]
    old = cache.get(url, {})
    if not old and record.get("observed_hash"):
        old = {"hash": record["observed_hash"], "checked": record["observed_at"], "source": url}
    now = datetime.now(timezone.utc)
    if url in cache and (now - datetime.fromisoformat(old["checked"])).total_seconds() < 300:
        return old, "使用五分鐘快取"
    try:
        fetched = fetcher("check", url)
    except ValueError:
        return old, "來源檢查失敗，保留上次成功資料"
    item = {**fetched, "previous": old.get("hash"), "checked": now.isoformat()}
    cache[url] = item
    status = "首次觀測" if not old else ("內容相同" if item["hash"] == old["hash"] else "來源內容變更，待人工驗證")
    return item, status

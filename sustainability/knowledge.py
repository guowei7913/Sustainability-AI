"""由呼叫端持有連線。V0.1 僅建立空的版本資料表與候選條文搜尋索引。"""

import sqlite3


def initialize(connection: sqlite3.Connection) -> None:
    connection.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS regulation_versions USING fts5(
            regulation_id UNINDEXED, revision UNINDEXED, jurisdiction,
            effective_from UNINDEXED, effective_until UNINDEXED,
            applicability, obligation, source_url UNINDEXED, article, body
        )
    """)

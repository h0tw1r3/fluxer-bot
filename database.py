import time

import aiosqlite


class Database:

    def __init__(self, path="bot.sqlite3"):
        self.path = path
        self.db = None

    async def open(self):
        self.db = await aiosqlite.connect(self.path)
        self.db.row_factory = aiosqlite.Row

        await self.db.execute("PRAGMA journal_mode=WAL")
        await self.db.execute("PRAGMA foreign_keys=ON")
        await self.db.execute("PRAGMA busy_timeout=5000")

        await self.db.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                thread_id TEXT PRIMARY KEY,
                owner_id TEXT NOT NULL,
                parent_channel_id TEXT NOT NULL,
                root_message_id TEXT NOT NULL,
                model TEXT,
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            )
        """)

        await self.db.commit()

    async def close(self):
        if self.db:
            await self.db.close()
            self.db = None

    async def create_conversation(
        self,
        thread_id,
        owner_id,
        parent_channel_id,
        root_message_id,
        model=None,
    ):
        now = int(time.time())

        await self.db.execute(
            """
            INSERT INTO conversations (
                thread_id,
                owner_id,
                parent_channel_id,
                root_message_id,
                model,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(thread_id),
                str(owner_id),
                str(parent_channel_id),
                str(root_message_id),
                model,
                now,
                now,
            ),
        )

        await self.db.commit()

    async def get_conversation(self, thread_id):
        cursor = await self.db.execute(
            """
            SELECT *
            FROM conversations
            WHERE thread_id = ?
            """,
            (str(thread_id),),
        )

        return await cursor.fetchone()

    async def update_activity(self, thread_id):
        await self.db.execute(
            """
            UPDATE conversations
            SET updated_at = ?
            WHERE thread_id = ?
            """,
            (int(time.time()), str(thread_id)),
        )

        await self.db.commit()

    async def delete_conversation(self, thread_id):
        await self.db.execute(
            "DELETE FROM conversations WHERE thread_id = ?",
            (str(thread_id),),
        )

        await self.db.commit()

    async def list_conversations(self, owner_id=None):
        if owner_id is not None:
            cursor = await self.db.execute(
                """
                SELECT *
                FROM conversations
                WHERE owner_id = ?
                ORDER BY updated_at DESC
                """,
                (str(owner_id),),
            )
        else:
            cursor = await self.db.execute(
                """
                SELECT *
                FROM conversations
                ORDER BY updated_at DESC
                """
            )

        return await cursor.fetchall()

import aiosqlite
import time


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

        await self.db.executescript("""
            CREATE TABLE IF NOT EXISTS conversations (
                thread_id TEXT PRIMARY KEY,
                owner_id TEXT NOT NULL,
                parent_channel_id TEXT NOT NULL,
                root_message_id TEXT NOT NULL,
                model TEXT,
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                thread_id TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                created_at INTEGER NOT NULL,

                FOREIGN KEY(thread_id)
                    REFERENCES conversations(thread_id)
                    ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_messages_thread
            ON messages(thread_id, id);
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

    async def get_history(self, thread_id):
        cursor = await self.db.execute(
            """
            SELECT role, content
            FROM messages
            WHERE thread_id = ?
            ORDER BY id ASC
            """,
            (str(thread_id),),
        )

        rows = await cursor.fetchall()

        return [
            {
                "role": row["role"],
                "content": row["content"],
            }
            for row in rows
        ]

    async def add_turn(self, thread_id, question, answer):
        now = int(time.time())

        await self.db.execute("BEGIN")

        try:
            await self.db.executemany(
                """
                INSERT INTO messages (
                    thread_id, role, content, created_at
                )
                VALUES (?, ?, ?, ?)
                """,
                [
                    (str(thread_id), "user", question, now),
                    (str(thread_id), "assistant", answer, now),
                ],
            )

            await self.db.execute(
                """
                UPDATE conversations
                SET updated_at = ?
                WHERE thread_id = ?
                """,
                (now, str(thread_id)),
            )

            await self.db.commit()

        except Exception:
            await self.db.rollback()
            raise

    async def forget(self, thread_id):
        """Clear messages but retain thread ownership."""

        await self.db.execute(
            "DELETE FROM messages WHERE thread_id = ?",
            (str(thread_id),),
        )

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

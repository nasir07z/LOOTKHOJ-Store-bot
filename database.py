import asyncpg
import json
from typing import Optional, Any
from config import DATABASE_URL


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS guild_config (
    guild_id BIGINT PRIMARY KEY,
    staff_role_id BIGINT,
    customer_role_id BIGINT,
    brand_name TEXT DEFAULT 'Lootkhoj Store',
    theme_color INTEGER DEFAULT 8141805,
    currency_symbol TEXT DEFAULT '৳',
    footer_text TEXT DEFAULT 'Lootkhoj Store • Fast, Trusted & Instant Delivery',
    footer_icon TEXT DEFAULT '',
    banner_url TEXT DEFAULT '',
    emoji_price TEXT DEFAULT '💰',
    emoji_stock TEXT DEFAULT '📦',
    emoji_buy TEXT DEFAULT '🛒',
    emoji_star TEXT DEFAULT '⭐',
    emoji_ticket TEXT DEFAULT '🎫',
    emoji_staff TEXT DEFAULT '🛡️',
    emoji_category TEXT DEFAULT '🏷️',
    emoji_details TEXT DEFAULT '📄',
    channels_json TEXT DEFAULT '{}',
    payment_methods TEXT DEFAULT 'bKash, Nagad, Rocket, Binance Pay'
);

CREATE TABLE IF NOT EXISTS products (
    id SERIAL PRIMARY KEY,
    guild_id BIGINT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    details TEXT DEFAULT '',
    price DOUBLE PRECISION NOT NULL,
    discount_percent INTEGER DEFAULT 0,
    stock INTEGER DEFAULT 0,
    category TEXT NOT NULL,
    item_icon TEXT DEFAULT '',
    product_image TEXT DEFAULT '',
    badge_emoji TEXT DEFAULT '✨',
    embed_color INTEGER,
    is_active INTEGER DEFAULT 1,
    highlight_channel_id BIGINT,
    highlight_message_id BIGINT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS orders (
    id SERIAL PRIMARY KEY,
    guild_id BIGINT NOT NULL,
    user_id BIGINT NOT NULL,
    product_id INTEGER NOT NULL,
    product_title TEXT NOT NULL,
    quantity INTEGER NOT NULL,
    total_price DOUBLE PRECISION NOT NULL,
    payment_method TEXT NOT NULL,
    customer_note TEXT DEFAULT '',
    status TEXT DEFAULT 'pending',
    channel_id BIGINT,
    claimed_by BIGINT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    completed_at TIMESTAMPTZ,
    rated INTEGER DEFAULT 0
);
ALTER TABLE orders ADD COLUMN IF NOT EXISTS rated INTEGER DEFAULT 0;

CREATE TABLE IF NOT EXISTS tickets (
    id SERIAL PRIMARY KEY,
    guild_id BIGINT NOT NULL,
    user_id BIGINT NOT NULL,
    channel_id BIGINT NOT NULL,
    ticket_type TEXT NOT NULL,
    subject TEXT DEFAULT '',
    description TEXT DEFAULT '',
    status TEXT DEFAULT 'open',
    claimed_by BIGINT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS feedbacks (
    id SERIAL PRIMARY KEY,
    guild_id BIGINT NOT NULL,
    user_id BIGINT NOT NULL,
    feedback_type TEXT NOT NULL,
    target_name TEXT NOT NULL,
    rating INTEGER NOT NULL,
    comment TEXT NOT NULL,
    custom_emoji TEXT DEFAULT '⭐',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS welcomer_config (
    guild_id BIGINT PRIMARY KEY,
    enabled INTEGER DEFAULT 0,
    welcome_channel_id BIGINT,
    goodbye_channel_id BIGINT,
    auto_role_id BIGINT,
    title TEXT DEFAULT 'Welcome to {server}!',
    description TEXT DEFAULT 'Hey {user}, welcome to **{server}**! You are member #{member_count}. Check out our store channels!',
    banner_url TEXT DEFAULT '',
    thumbnail_mode TEXT DEFAULT 'avatar',
    custom_icon TEXT DEFAULT '',
    embed_color INTEGER DEFAULT 8141805,
    dm_welcome INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS antinuke_config (
    guild_id BIGINT PRIMARY KEY,
    enabled INTEGER DEFAULT 1,
    punishment TEXT DEFAULT 'strip_roles',
    threshold INTEGER DEFAULT 3,
    window_seconds INTEGER DEFAULT 10,
    anti_bot INTEGER DEFAULT 1,
    log_channel_id BIGINT
);

CREATE TABLE IF NOT EXISTS antinuke_whitelist (
    guild_id BIGINT NOT NULL,
    user_id BIGINT NOT NULL,
    PRIMARY KEY (guild_id, user_id)
);

CREATE TABLE IF NOT EXISTS warnings (
    id SERIAL PRIMARY KEY,
    guild_id BIGINT NOT NULL,
    user_id BIGINT NOT NULL,
    moderator_id BIGINT NOT NULL,
    reason TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
"""


class Database:
    def __init__(self, dsn: str = DATABASE_URL):
        self.dsn = dsn
        self.pool: Optional[asyncpg.Pool] = None

    async def connect(self):
        if not self.dsn:
            raise RuntimeError("DATABASE_URL is missing! Set your Supabase Postgres URL in .env / Railway Variables.")
        # statement_cache_size=0 is required for Supabase PgBouncer transaction pooler (port 6543)
        self.pool = await asyncpg.create_pool(
            dsn=self.dsn,
            min_size=1,
            max_size=10,
            statement_cache_size=0,
        )
        async with self.pool.acquire() as conn:
            await conn.execute(SCHEMA_SQL)

    async def close(self):
        if self.pool:
            await self.pool.close()

    # ---------- Guild Config ----------
    async def get_guild_config(self, guild_id: int) -> dict:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT * FROM guild_config WHERE guild_id = $1", guild_id
            )
            if row:
                data = dict(row)
                data["channels"] = json.loads(data.get("channels_json") or "{}")
                return data
            await conn.execute(
                "INSERT INTO guild_config (guild_id) VALUES ($1) ON CONFLICT DO NOTHING",
                guild_id,
            )
            row = await conn.fetchrow(
                "SELECT * FROM guild_config WHERE guild_id = $1", guild_id
            )
            data = dict(row)
            data["channels"] = json.loads(data.get("channels_json") or "{}")
            return data

    async def update_guild_config(self, guild_id: int, **kwargs):
        await self.get_guild_config(guild_id)
        if "channels" in kwargs:
            kwargs["channels_json"] = json.dumps(kwargs.pop("channels"))
        if not kwargs:
            return
        keys = list(kwargs.keys())
        sets = ", ".join(f"{k} = ${i + 1}" for i, k in enumerate(keys))
        values = [kwargs[k] for k in keys] + [guild_id]
        async with self.pool.acquire() as conn:
            await conn.execute(
                f"UPDATE guild_config SET {sets} WHERE guild_id = ${len(values)}",
                *values,
            )

    # ---------- Products ----------
    async def add_product(
        self,
        guild_id: int,
        title: str,
        description: str,
        details: str,
        price: float,
        stock: int,
        category: str,
        item_icon: str = "",
        product_image: str = "",
        badge_emoji: str = "✨",
        embed_color: Optional[int] = None,
    ) -> int:
        async with self.pool.acquire() as conn:
            return await conn.fetchval(
                """
                INSERT INTO products
                (guild_id, title, description, details, price, stock, category, item_icon, product_image, badge_emoji, embed_color)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
                RETURNING id
                """,
                guild_id, title, description, details, price, stock, category, item_icon, product_image, badge_emoji, embed_color,
            )

    async def get_product(self, product_id: int, guild_id: Optional[int] = None) -> Optional[dict]:
        async with self.pool.acquire() as conn:
            if guild_id:
                row = await conn.fetchrow(
                    "SELECT * FROM products WHERE id = $1 AND guild_id = $2", product_id, guild_id
                )
            else:
                row = await conn.fetchrow("SELECT * FROM products WHERE id = $1", product_id)
            return dict(row) if row else None

    async def list_products(
        self, guild_id: int, category: Optional[str] = None, active_only: bool = False
    ) -> list[dict]:
        q = "SELECT * FROM products WHERE guild_id = $1"
        params: list[Any] = [guild_id]
        if category:
            params.append(category)
            q += f" AND category = ${len(params)}"
        if active_only:
            q += " AND is_active = 1"
        q += " ORDER BY id DESC"
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(q, *params)
            return [dict(r) for r in rows]

    async def search_products(self, guild_id: int, query: str) -> list[dict]:
        like = f"%{query}%"
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM products WHERE guild_id = $1 AND (title ILIKE $2 OR description ILIKE $2 OR details ILIKE $2) ORDER BY id DESC",
                guild_id, like,
            )
            return [dict(r) for r in rows]

    async def update_product(self, product_id: int, guild_id: int, **kwargs):
        if not kwargs:
            return
        keys = list(kwargs.keys())
        sets = ", ".join(f"{k} = ${i + 1}" for i, k in enumerate(keys))
        values = [kwargs[k] for k in keys] + [product_id, guild_id]
        async with self.pool.acquire() as conn:
            await conn.execute(
                f"UPDATE products SET {sets} WHERE id = ${len(keys) + 1} AND guild_id = ${len(keys) + 2}",
                *values,
            )

    async def delete_product(self, product_id: int, guild_id: int) -> bool:
        async with self.pool.acquire() as conn:
            res = await conn.execute(
                "DELETE FROM products WHERE id = $1 AND guild_id = $2", product_id, guild_id
            )
            return res.endswith("1")

    # ---------- Orders ----------
    async def create_order(
        self,
        guild_id: int,
        user_id: int,
        product_id: int,
        product_title: str,
        quantity: int,
        total_price: float,
        payment_method: str,
        customer_note: str = "",
        channel_id: Optional[int] = None,
    ) -> int:
        async with self.pool.acquire() as conn:
            return await conn.fetchval(
                """
                INSERT INTO orders
                (guild_id, user_id, product_id, product_title, quantity, total_price, payment_method, customer_note, channel_id)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
                RETURNING id
                """,
                guild_id, user_id, product_id, product_title, quantity, total_price, payment_method, customer_note, channel_id,
            )

    async def get_order(self, order_id: int, guild_id: Optional[int] = None) -> Optional[dict]:
        async with self.pool.acquire() as conn:
            if guild_id:
                row = await conn.fetchrow(
                    "SELECT * FROM orders WHERE id = $1 AND guild_id = $2", order_id, guild_id
                )
            else:
                row = await conn.fetchrow("SELECT * FROM orders WHERE id = $1", order_id)
            return dict(row) if row else None

    async def get_order_by_channel(self, channel_id: int) -> Optional[dict]:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT * FROM orders WHERE channel_id = $1", channel_id
            )
            return dict(row) if row else None

    async def update_order(self, order_id: int, **kwargs):
        if not kwargs:
            return
        keys = list(kwargs.keys())
        sets = ", ".join(f"{k} = ${i + 1}" for i, k in enumerate(keys))
        values = [kwargs[k] for k in keys] + [order_id]
        async with self.pool.acquire() as conn:
            await conn.execute(
                f"UPDATE orders SET {sets} WHERE id = ${len(values)}", *values
            )

    async def list_user_orders(self, guild_id: int, user_id: int) -> list[dict]:
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM orders WHERE guild_id = $1 AND user_id = $2 ORDER BY id DESC LIMIT 10",
                guild_id, user_id,
            )
            return [dict(r) for r in rows]

    # ---------- Tickets ----------
    async def create_ticket(
        self,
        guild_id: int,
        user_id: int,
        channel_id: int,
        ticket_type: str,
        subject: str,
        description: str,
    ) -> int:
        async with self.pool.acquire() as conn:
            return await conn.fetchval(
                """
                INSERT INTO tickets (guild_id, user_id, channel_id, ticket_type, subject, description)
                VALUES ($1, $2, $3, $4, $5, $6)
                RETURNING id
                """,
                guild_id, user_id, channel_id, ticket_type, subject, description,
            )

    async def get_ticket_by_channel(self, channel_id: int) -> Optional[dict]:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT * FROM tickets WHERE channel_id = $1", channel_id
            )
            return dict(row) if row else None

    async def update_ticket(self, ticket_id: int, **kwargs):
        if not kwargs:
            return
        keys = list(kwargs.keys())
        sets = ", ".join(f"{k} = ${i + 1}" for i, k in enumerate(keys))
        values = [kwargs[k] for k in keys] + [ticket_id]
        async with self.pool.acquire() as conn:
            await conn.execute(
                f"UPDATE tickets SET {sets} WHERE id = ${len(values)}", *values
            )

    # ---------- Feedback ----------
    async def add_feedback(
        self,
        guild_id: int,
        user_id: int,
        feedback_type: str,
        target_name: str,
        rating: int,
        comment: str,
        custom_emoji: str = "⭐",
    ) -> int:
        async with self.pool.acquire() as conn:
            return await conn.fetchval(
                """
                INSERT INTO feedbacks (guild_id, user_id, feedback_type, target_name, rating, comment, custom_emoji)
                VALUES ($1, $2, $3, $4, $5, $6, $7)
                RETURNING id
                """,
                guild_id, user_id, feedback_type, target_name, rating, comment, custom_emoji,
            )

    # ---------- Welcomer ----------
    async def get_welcomer(self, guild_id: int) -> dict:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT * FROM welcomer_config WHERE guild_id = $1", guild_id
            )
            if row:
                return dict(row)
            await conn.execute(
                "INSERT INTO welcomer_config (guild_id) VALUES ($1) ON CONFLICT DO NOTHING",
                guild_id,
            )
            row = await conn.fetchrow(
                "SELECT * FROM welcomer_config WHERE guild_id = $1", guild_id
            )
            return dict(row)

    async def update_welcomer(self, guild_id: int, **kwargs):
        await self.get_welcomer(guild_id)
        if not kwargs:
            return
        keys = list(kwargs.keys())
        sets = ", ".join(f"{k} = ${i + 1}" for i, k in enumerate(keys))
        values = [kwargs[k] for k in keys] + [guild_id]
        async with self.pool.acquire() as conn:
            await conn.execute(
                f"UPDATE welcomer_config SET {sets} WHERE guild_id = ${len(values)}",
                *values,
            )

    # ---------- Anti-Nuke ----------
    async def get_antinuke(self, guild_id: int) -> dict:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT * FROM antinuke_config WHERE guild_id = $1", guild_id
            )
            if row:
                return dict(row)
            await conn.execute(
                "INSERT INTO antinuke_config (guild_id) VALUES ($1) ON CONFLICT DO NOTHING",
                guild_id,
            )
            row = await conn.fetchrow(
                "SELECT * FROM antinuke_config WHERE guild_id = $1", guild_id
            )
            return dict(row)

    async def update_antinuke(self, guild_id: int, **kwargs):
        await self.get_antinuke(guild_id)
        if not kwargs:
            return
        keys = list(kwargs.keys())
        sets = ", ".join(f"{k} = ${i + 1}" for i, k in enumerate(keys))
        values = [kwargs[k] for k in keys] + [guild_id]
        async with self.pool.acquire() as conn:
            await conn.execute(
                f"UPDATE antinuke_config SET {sets} WHERE guild_id = ${len(values)}",
                *values,
            )

    async def is_whitelisted(self, guild_id: int, user_id: int) -> bool:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT 1 FROM antinuke_whitelist WHERE guild_id = $1 AND user_id = $2",
                guild_id, user_id,
            )
            return row is not None

    async def add_whitelist(self, guild_id: int, user_id: int):
        async with self.pool.acquire() as conn:
            await conn.execute(
                "INSERT INTO antinuke_whitelist (guild_id, user_id) VALUES ($1, $2) ON CONFLICT DO NOTHING",
                guild_id, user_id,
            )

    async def remove_whitelist(self, guild_id: int, user_id: int):
        async with self.pool.acquire() as conn:
            await conn.execute(
                "DELETE FROM antinuke_whitelist WHERE guild_id = $1 AND user_id = $2",
                guild_id, user_id,
            )

    async def list_whitelist(self, guild_id: int) -> list[int]:
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT user_id FROM antinuke_whitelist WHERE guild_id = $1", guild_id
            )
            return [r["user_id"] for r in rows]

    # ---------- Warnings ----------
    async def add_warning(self, guild_id: int, user_id: int, moderator_id: int, reason: str) -> int:
        async with self.pool.acquire() as conn:
            return await conn.fetchval(
                "INSERT INTO warnings (guild_id, user_id, moderator_id, reason) VALUES ($1, $2, $3, $4) RETURNING id",
                guild_id, user_id, moderator_id, reason,
            )

    async def get_warnings(self, guild_id: int, user_id: int) -> list[dict]:
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM warnings WHERE guild_id = $1 AND user_id = $2 ORDER BY id DESC",
                guild_id, user_id,
            )
            return [dict(r) for r in rows]

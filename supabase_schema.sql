-- Optional: Run this in Supabase SQL Editor if you want to inspect tables beforehand.
-- Note: bot.py also runs this automatically on startup!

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
    completed_at TIMESTAMPTZ
);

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

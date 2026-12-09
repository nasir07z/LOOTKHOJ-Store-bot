import os
from dotenv import load_dotenv

load_dotenv()

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "")
DATABASE_URL = os.getenv("DATABASE_URL", "")
DEFAULT_PREFIX = os.getenv("DEFAULT_PREFIX", "!")

# Store product categories
PRODUCT_CATEGORIES = {
    "gaming_currency": {
        "label": "Gaming Currency",
        "channel_name": "💎・gaming-currency",
        "emoji": "💎",
        "description": "In-game currencies, UC, Diamonds, VP, Robux, Gems & more.",
    },
    "gaming_subscription": {
        "label": "Gaming Subscription",
        "channel_name": "🎮・gaming-subscription",
        "emoji": "🎮",
        "description": "Game Pass, PS Plus, EA Play, Battle Pass & gaming memberships.",
    },
    "digital_products": {
        "label": "Digital Products",
        "channel_name": "📦・digital-products",
        "emoji": "📦",
        "description": "Software keys, gift cards, courses, templates & digital assets.",
    },
    "digital_subscription": {
        "label": "Digital Subscription",
        "channel_name": "🔑・digital-subscription",
        "emoji": "🔑",
        "description": "Canva Pro, ChatGPT Plus, Adobe, VPNs & productivity tools.",
    },
    "ott_subscription": {
        "label": "OTT Subscription",
        "channel_name": "🎬・ott-subscription",
        "emoji": "🎬",
        "description": "Netflix, Prime Video, Disney+, Crunchyroll, Spotify & streaming.",
    },
    "discord_items": {
        "label": "Discord Items",
        "channel_name": "👾・discord-items",
        "emoji": "👾",
        "description": "Discord Nitro, Server Boosts, Decorations & Profile Effects.",
    },
    "others": {
        "label": "Others",
        "channel_name": "🛒・others",
        "emoji": "🛒",
        "description": "Custom orders, bundles & special digital services.",
    },
}

ORDER_STATUSES = {
    "pending": "🟡 Pending",
    "processing": "🔵 Processing",
    "verified": "🟣 Payment Verified",
    "completed": "🟢 Completed",
    "cancelled": "🔴 Cancelled",
}

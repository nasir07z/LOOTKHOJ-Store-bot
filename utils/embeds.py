import discord
from datetime import datetime, timezone
from typing import Optional
from config import PRODUCT_CATEGORIES, ORDER_STATUSES


def is_valid_url(url: Optional[str]) -> bool:
    return bool(url and (url.startswith("http://") or url.startswith("https://")))


def apply_brand_footer(embed: discord.Embed, cfg: dict, extra: str = "") -> discord.Embed:
    footer_text = cfg.get("footer_text") or "Lootkhoj Store"
    if extra:
        footer_text = f"{footer_text} • {extra}"
    footer_icon = cfg.get("footer_icon") or None
    if not is_valid_url(footer_icon):
        footer_icon = None
    embed.set_footer(text=footer_text, icon_url=footer_icon)
    embed.timestamp = datetime.now(timezone.utc)
    return embed


def build_product_embed(product: dict, cfg: dict) -> discord.Embed:
    currency = cfg.get("currency_symbol", "৳")
    e_price = cfg.get("emoji_price", "💰")
    e_stock = cfg.get("emoji_stock", "📦")
    e_cat = cfg.get("emoji_category", "🏷️")
    e_details = cfg.get("emoji_details", "📄")
    badge = product.get("badge_emoji") or "✨"
    cat_info = PRODUCT_CATEGORIES.get(product["category"], {"label": product["category"], "emoji": "🛒"})

    base_price = float(product["price"])
    discount = int(product.get("discount_percent") or 0)
    if discount > 0:
        final_price = round(base_price * (100 - discount) / 100, 2)
        price_str = f"~~{currency}{base_price:,.2f}~~ **{currency}{final_price:,.2f}** (`-{discount}% OFF`)"
    else:
        price_str = f"**{currency}{base_price:,.2f}**"

    default_color = product.get("embed_color") or cfg.get("theme_color", 0x7C3AED)
    stock = int(product["stock"])
    if not product.get("is_active", 1):
        stock_str = "🔴 **Unavailable / Paused**"
        color = 0xEF4444
    elif stock < 0:
        stock_str = "♾️ **Unlimited Stock**"
        color = default_color
    elif stock == 0:
        stock_str = "🔴 **Out of Stock**"
        color = 0xEF4444
    else:
        stock_str = f"🟢 **{stock} Available**"
        color = default_color

    desc_blocks = [product["description"]]
    if product.get("details"):
        desc_blocks.append(f"\n**{e_details} Product Details**\n>>> {product['details']}")

    embed = discord.Embed(
        title=f"{badge} {product['title']}",
        description="\n".join(desc_blocks),
        color=color,
    )
    embed.set_author(name=f"{cfg.get('brand_name', 'Lootkhoj Store')} • Verified Product")
    embed.add_field(name=f"{e_price} Price", value=price_str, inline=True)
    embed.add_field(name=f"{e_stock} Stock", value=stock_str, inline=True)
    embed.add_field(
        name=f"{e_cat} Category",
        value=f"{cat_info['emoji']} `{cat_info['label']}`",
        inline=True,
    )

    if is_valid_url(product.get("item_icon")):
        embed.set_thumbnail(url=product["item_icon"])
    if is_valid_url(product.get("product_image")):
        embed.set_image(url=product["product_image"])

    return apply_brand_footer(embed, cfg, extra=f"Product ID: #{product['id']}")


def build_product_details_embed(product: dict, cfg: dict) -> discord.Embed:
    currency = cfg.get("currency_symbol", "৳")
    e_details = cfg.get("emoji_details", "📄")
    badge = product.get("badge_emoji") or "✨"
    color = product.get("embed_color") or cfg.get("theme_color", 0x7C3AED)

    base_price = float(product["price"])
    discount = int(product.get("discount_percent") or 0)
    final_price = round(base_price * (100 - discount) / 100, 2) if discount > 0 else base_price

    embed = discord.Embed(
        title=f"{e_details} Full Details — {badge} {product['title']}",
        description=f"**Description:**\n{product['description']}\n\n**Specifications & Warranty:**\n>>> {product.get('details') or 'Instant digital delivery with full support.'}",
        color=color,
    )
    embed.add_field(name=f"{cfg.get('emoji_price', '💰')} Price", value=f"**{currency}{final_price:,.2f}**", inline=True)
    stock_txt = "♾️ Unlimited" if int(product["stock"]) < 0 else str(product["stock"])
    embed.add_field(name=f"{cfg.get('emoji_stock', '📦')} Stock", value=f"`{stock_txt}`", inline=True)

    if is_valid_url(product.get("item_icon")):
        embed.set_thumbnail(url=product["item_icon"])
    if is_valid_url(product.get("product_image")):
        embed.set_image(url=product["product_image"])

    return apply_brand_footer(embed, cfg, extra=f"Product ID: #{product['id']}")


def build_order_embed(order: dict, product: Optional[dict], cfg: dict, customer: Optional[discord.abc.User] = None) -> discord.Embed:
    currency = cfg.get("currency_symbol", "৳")
    status_label = ORDER_STATUSES.get(order["status"], order["status"])
    color_map = {
        "pending": 0xF59E0B,
        "processing": 0x3B82F6,
        "verified": 0x8B5CF6,
        "completed": 0x10B981,
        "cancelled": 0xEF4444,
    }
    color = color_map.get(order["status"], cfg.get("theme_color", 0x7C3AED))

    embed = discord.Embed(
        title=f"{cfg.get('emoji_ticket', '🎫')} Order #{order['id']} — {order['product_title']}",
        description=(
            f"**Status:** {status_label}\n"
            f"Thank you for ordering from **{cfg.get('brand_name', 'Lootkhoj Store')}**! "
            "Use the buttons below to ping staff or manage this order."
        ),
        color=color,
    )
    embed.add_field(name="👤 Customer", value=f"<@{order['user_id']}>", inline=True)
    embed.add_field(name="🔢 Quantity", value=f"`{order['quantity']}`", inline=True)
    embed.add_field(
        name=f"{cfg.get('emoji_price', '💰')} Total Price",
        value=f"**{currency}{float(order['total_price']):,.2f}**",
        inline=True,
    )
    embed.add_field(name="💳 Payment Method", value=f"`{order['payment_method']}`", inline=True)
    if order.get("claimed_by"):
        embed.add_field(name=f"{cfg.get('emoji_staff', '🛡️')} Handled By", value=f"<@{order['claimed_by']}>", inline=True)
    if order.get("customer_note"):
        embed.add_field(name="📝 Customer Note / ID", value=order["customer_note"], inline=False)

    if product and is_valid_url(product.get("item_icon")):
        embed.set_thumbnail(url=product["item_icon"])
    elif customer:
        embed.set_thumbnail(url=customer.display_avatar.url)

    return apply_brand_footer(embed, cfg, extra=f"Order ID: #{order['id']}")


def build_feedback_embed(
    feedback_type: str,
    target_name: str,
    rating: int,
    comment: str,
    user: discord.abc.User,
    cfg: dict,
    custom_emoji: str = "",
) -> discord.Embed:
    star = custom_emoji or cfg.get("emoji_star", "⭐")
    stars_display = star * max(1, min(5, rating))
    type_titles = {
        "product": "📦 Product Review",
        "staff": f"{cfg.get('emoji_staff', '🛡️')} Staff Review",
        "store": "🏬 Store Review",
    }
    embed = discord.Embed(
        title=f"{type_titles.get(feedback_type, '⭐ Review')} — {target_name}",
        description=f">>> {comment}",
        color=cfg.get("theme_color", 0x7C3AED),
    )
    embed.add_field(name="Rating", value=f"{stars_display} (`{rating}/5`)", inline=True)
    embed.add_field(name="Reviewed By", value=user.mention, inline=True)
    embed.set_thumbnail(url=user.display_avatar.url)
    return apply_brand_footer(embed, cfg, extra="Verified Feedback")

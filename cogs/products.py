import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional
from config import PRODUCT_CATEGORIES
from utils.embeds import build_product_embed, build_product_details_embed, apply_brand_footer

CATEGORY_CHOICES = [
    app_commands.Choice(name=f"{v['emoji']} {v['label']}", value=k)
    for k, v in PRODUCT_CATEGORIES.items()
]


def make_product_card_view(product_id: int, cfg: dict, is_available: bool = True) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    buy_emoji = cfg.get("emoji_buy", "🛒")
    details_emoji = cfg.get("emoji_details", "📄")
    stock_emoji = cfg.get("emoji_stock", "📦")

    buy_btn = discord.ui.Button(
        label="Buy Now" if is_available else "Out of Stock",
        style=discord.ButtonStyle.success if is_available else discord.ButtonStyle.secondary,
        emoji=buy_emoji,
        custom_id=f"lk_buy:{product_id}",
        disabled=not is_available,
    )
    details_btn = discord.ui.Button(
        label="Product Details",
        style=discord.ButtonStyle.secondary,
        emoji=details_emoji,
        custom_id=f"lk_details:{product_id}",
    )
    stock_btn = discord.ui.Button(
        label="Refresh Stock",
        style=discord.ButtonStyle.primary,
        emoji=stock_emoji,
        custom_id=f"lk_stock:{product_id}",
    )
    view.add_item(buy_btn)
    view.add_item(details_btn)
    view.add_item(stock_btn)
    return view


class ProductAddModal(discord.ui.Modal, title="Add New Product"):
    prod_title = discord.ui.TextInput(
        label="Product Title (GIF/custom emojis supported)",
        placeholder="<a:nitro:12345> Discord Nitro 1 Month",
        max_length=150,
    )
    description = discord.ui.TextInput(
        label="Description",
        style=discord.TextStyle.paragraph,
        placeholder="Overview of the product...",
        max_length=1500,
    )
    details = discord.ui.TextInput(
        label="Product Details (Delivery, Warranty, Region)",
        style=discord.TextStyle.paragraph,
        required=False,
        placeholder="• Delivery: Instant\n• Warranty: 30 Days\n• Region: Global",
        max_length=1500,
    )
    price = discord.ui.TextInput(
        label="Price (numbers only, e.g. 450)",
        placeholder="450",
        max_length=20,
    )
    stock = discord.ui.TextInput(
        label="Stock (-1 for Unlimited)",
        placeholder="25",
        max_length=15,
    )

    def __init__(self, bot, category: str, item_icon: str, product_image: str, badge_emoji: str, embed_color: Optional[int]):
        super().__init__()
        self.bot = bot
        self.category = category
        self.item_icon = item_icon
        self.product_image = product_image
        self.badge_emoji = badge_emoji
        self.embed_color = embed_color

    async def on_submit(self, interaction: discord.Interaction):
        try:
            price_val = float(self.price.value.strip())
            stock_val = int(self.stock.value.strip())
        except ValueError:
            return await interaction.response.send_message(
                "❌ Price must be a number and Stock must be an integer (use `-1` for unlimited).",
                ephemeral=True,
            )

        pid = await self.bot.db.add_product(
            guild_id=interaction.guild_id,
            title=self.prod_title.value.strip(),
            description=self.description.value.strip(),
            details=self.details.value.strip(),
            price=price_val,
            stock=stock_val,
            category=self.category,
            item_icon=self.item_icon,
            product_image=self.product_image,
            badge_emoji=self.badge_emoji or "✨",
            embed_color=self.embed_color,
        )
        product = await self.bot.db.get_product(pid)
        cfg = await self.bot.db.get_guild_config(interaction.guild_id)
        embed = build_product_embed(product, cfg)
        await interaction.response.send_message(
            content=f"✅ Product **#{pid}** created! Use `/product highlight product_id:{pid}` to post it with a Buy Now button.",
            embed=embed,
            ephemeral=True,
        )


class ProductEditModal(discord.ui.Modal, title="Edit Product Details"):
    prod_title = discord.ui.TextInput(label="Product Title", max_length=150)
    description = discord.ui.TextInput(
        label="Description", style=discord.TextStyle.paragraph, max_length=1500
    )
    details = discord.ui.TextInput(
        label="Product Details (Specs, Delivery, Warranty)",
        style=discord.TextStyle.paragraph,
        required=False,
        max_length=1500,
    )
    price = discord.ui.TextInput(label="Price", max_length=20)
    stock = discord.ui.TextInput(label="Stock (-1 = Unlimited)", max_length=15)

    def __init__(self, bot, product: dict, item_icon: Optional[str], product_image: Optional[str], badge_emoji: Optional[str], embed_color: Optional[int]):
        super().__init__()
        self.bot = bot
        self.product = product
        self.item_icon = item_icon
        self.product_image = product_image
        self.badge_emoji = badge_emoji
        self.embed_color = embed_color

        self.prod_title.default = product["title"]
        self.description.default = product["description"]
        self.details.default = product.get("details") or ""
        self.price.default = str(product["price"])
        self.stock.default = str(product["stock"])

    async def on_submit(self, interaction: discord.Interaction):
        try:
            price_val = float(self.price.value.strip())
            stock_val = int(self.stock.value.strip())
        except ValueError:
            return await interaction.response.send_message(
                "❌ Invalid price or stock value.", ephemeral=True
            )

        updates = {
            "title": self.prod_title.value.strip(),
            "description": self.description.value.strip(),
            "details": self.details.value.strip(),
            "price": price_val,
            "stock": stock_val,
        }
        if self.item_icon is not None:
            updates["item_icon"] = self.item_icon
        if self.product_image is not None:
            updates["product_image"] = self.product_image
        if self.badge_emoji is not None:
            updates["badge_emoji"] = self.badge_emoji
        if self.embed_color is not None:
            updates["embed_color"] = self.embed_color

        await self.bot.db.update_product(self.product["id"], interaction.guild_id, **updates)
        updated = await self.bot.db.get_product(self.product["id"])
        cfg = await self.bot.db.get_guild_config(interaction.guild_id)
        embed = build_product_embed(updated, cfg)

        if updated.get("highlight_channel_id") and updated.get("highlight_message_id"):
            ch = interaction.guild.get_channel(updated["highlight_channel_id"])
            if ch:
                try:
                    msg = await ch.fetch_message(updated["highlight_message_id"])
                    avail = bool(updated["is_active"] and (updated["stock"] != 0))
                    await msg.edit(embed=embed, view=make_product_card_view(updated["id"], cfg, avail))
                except Exception:
                    pass

        await interaction.response.send_message(
            content=f"✅ Product **#{updated['id']}** updated!", embed=embed, ephemeral=True
        )


class ProductsCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    product_group = app_commands.Group(name="product", description="Manage Lootkhoj Store products")

    async def product_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[int]]:
        products = await self.bot.db.list_products(interaction.guild_id)
        choices = []
        for p in products:
            label = f"#{p['id']} — {p['title'][:60]}"
            if current.lower() in label.lower():
                choices.append(app_commands.Choice(name=label[:100], value=p["id"]))
        return choices[:25]

    @product_group.command(name="add", description="Add a new product to the store.")
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.choices(category=CATEGORY_CHOICES)
    @app_commands.describe(
        category="Store category for this product",
        item_icon="Thumbnail/icon image URL",
        product_image="Large product banner image URL",
        badge_emoji="Title badge or animated GIF emoji",
        color_hex="Custom embed hex color (e.g. #8B5CF6)",
    )
    async def product_add(
        self,
        interaction: discord.Interaction,
        category: str,
        item_icon: Optional[str] = "",
        product_image: Optional[str] = "",
        badge_emoji: Optional[str] = "✨",
        color_hex: Optional[str] = None,
    ):
        color_val = None
        if color_hex:
            try:
                color_val = int(color_hex.strip().lstrip("#"), 16)
            except ValueError:
                return await interaction.response.send_message("❌ Invalid hex color.", ephemeral=True)

        await interaction.response.send_modal(
            ProductAddModal(self.bot, category, item_icon or "", product_image or "", badge_emoji or "✨", color_val)
        )

    @product_group.command(name="edit", description="Edit an existing product.")
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.autocomplete(product_id=product_autocomplete)
    async def product_edit(
        self,
        interaction: discord.Interaction,
        product_id: int,
        item_icon: Optional[str] = None,
        product_image: Optional[str] = None,
        badge_emoji: Optional[str] = None,
        color_hex: Optional[str] = None,
    ):
        product = await self.bot.db.get_product(product_id, interaction.guild_id)
        if not product:
            return await interaction.response.send_message("❌ Product not found.", ephemeral=True)
        color_val = None
        if color_hex:
            try:
                color_val = int(color_hex.strip().lstrip("#"), 16)
            except ValueError:
                return await interaction.response.send_message("❌ Invalid hex color.", ephemeral=True)

        await interaction.response.send_modal(
            ProductEditModal(self.bot, product, item_icon, product_image, badge_emoji, color_val)
        )

    @product_group.command(name="remove", description="Remove a product from the store.")
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.autocomplete(product_id=product_autocomplete)
    async def product_remove(self, interaction: discord.Interaction, product_id: int):
        product = await self.bot.db.get_product(product_id, interaction.guild_id)
        if not product:
            return await interaction.response.send_message("❌ Product not found.", ephemeral=True)

        if product.get("highlight_channel_id") and product.get("highlight_message_id"):
            ch = interaction.guild.get_channel(product["highlight_channel_id"])
            if ch:
                try:
                    msg = await ch.fetch_message(product["highlight_message_id"])
                    await msg.delete()
                except Exception:
                    pass

        await self.bot.db.delete_product(product_id, interaction.guild_id)
        await interaction.response.send_message(
            f"🗑️ Removed product **#{product_id} — {product['title']}**.", ephemeral=True
        )

    @product_group.command(
        name="highlight",
        description="Post a highlighted product card with Buy Now & Product Details buttons.",
    )
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.autocomplete(product_id=product_autocomplete)
    async def product_highlight(
        self,
        interaction: discord.Interaction,
        product_id: int,
        channel: Optional[discord.TextChannel] = None,
    ):
        product = await self.bot.db.get_product(product_id, interaction.guild_id)
        if not product:
            return await interaction.response.send_message("❌ Product not found.", ephemeral=True)

        cfg = await self.bot.db.get_guild_config(interaction.guild_id)
        target = channel
        if not target:
            ch_id = cfg["channels"].get(f"cat_{product['category']}")
            target = interaction.guild.get_channel(ch_id) if ch_id else interaction.channel

        embed = build_product_embed(product, cfg)
        avail = bool(product["is_active"] and (product["stock"] != 0))
        msg = await target.send(embed=embed, view=make_product_card_view(product["id"], cfg, avail))

        await self.bot.db.update_product(
            product["id"],
            interaction.guild_id,
            highlight_channel_id=target.id,
            highlight_message_id=msg.id,
        )
        await interaction.response.send_message(
            f"✨ Highlighted **{product['title']}** in {target.mention}!", ephemeral=True
        )

    @product_group.command(name="restock", description="Quickly add or set stock for a product.")
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.autocomplete(product_id=product_autocomplete)
    async def product_restock(
        self, interaction: discord.Interaction, product_id: int, new_stock: int
    ):
        product = await self.bot.db.get_product(product_id, interaction.guild_id)
        if not product:
            return await interaction.response.send_message("❌ Product not found.", ephemeral=True)

        await self.bot.db.update_product(product_id, interaction.guild_id, stock=new_stock)
        updated = await self.bot.db.get_product(product_id, interaction.guild_id)
        cfg = await self.bot.db.get_guild_config(interaction.guild_id)
        embed = build_product_embed(updated, cfg)

        if updated.get("highlight_channel_id") and updated.get("highlight_message_id"):
            ch = interaction.guild.get_channel(updated["highlight_channel_id"])
            if ch:
                try:
                    msg = await ch.fetch_message(updated["highlight_message_id"])
                    avail = bool(updated["is_active"] and (updated["stock"] != 0))
                    await msg.edit(embed=embed, view=make_product_card_view(updated["id"], cfg, avail))
                except Exception:
                    pass

        await interaction.response.send_message(
            f"📦 Updated stock for **{updated['title']}** to `{new_stock}`.", ephemeral=True
        )

    @product_group.command(name="flash-sale", description="Apply a discount percentage to a product.")
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.autocomplete(product_id=product_autocomplete)
    async def product_flash_sale(
        self,
        interaction: discord.Interaction,
        product_id: int,
        discount_percent: app_commands.Range[int, 0, 95],
    ):
        product = await self.bot.db.get_product(product_id, interaction.guild_id)
        if not product:
            return await interaction.response.send_message("❌ Product not found.", ephemeral=True)

        await self.bot.db.update_product(
            product_id, interaction.guild_id, discount_percent=discount_percent
        )
        updated = await self.bot.db.get_product(product_id, interaction.guild_id)
        cfg = await self.bot.db.get_guild_config(interaction.guild_id)
        embed = build_product_embed(updated, cfg)

        if updated.get("highlight_channel_id") and updated.get("highlight_message_id"):
            ch = interaction.guild.get_channel(updated["highlight_channel_id"])
            if ch:
                try:
                    msg = await ch.fetch_message(updated["highlight_message_id"])
                    avail = bool(updated["is_active"] and (updated["stock"] != 0))
                    await msg.edit(embed=embed, view=make_product_card_view(updated["id"], cfg, avail))
                except Exception:
                    pass

        await interaction.response.send_message(
            f"🔥 Discount set to `{discount_percent}%` for **{updated['title']}**!", ephemeral=True
        )

    @product_group.command(name="toggle", description="Enable or pause a product.")
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.autocomplete(product_id=product_autocomplete)
    async def product_toggle(self, interaction: discord.Interaction, product_id: int):
        product = await self.bot.db.get_product(product_id, interaction.guild_id)
        if not product:
            return await interaction.response.send_message("❌ Product not found.", ephemeral=True)

        new_state = 0 if product["is_active"] else 1
        await self.bot.db.update_product(product_id, interaction.guild_id, is_active=new_state)
        state_str = "🟢 Active" if new_state else "🔴 Paused"
        await interaction.response.send_message(
            f"Product **#{product_id}** is now {state_str}.", ephemeral=True
        )

    @product_group.command(name="list", description="List store products (optionally filtered by category).")
    @app_commands.choices(category=CATEGORY_CHOICES)
    async def product_list(
        self, interaction: discord.Interaction, category: Optional[str] = None
    ):
        products = await self.bot.db.list_products(interaction.guild_id, category=category)
        cfg = await self.bot.db.get_guild_config(interaction.guild_id)
        currency = cfg.get("currency_symbol", "৳")

        if not products:
            return await interaction.response.send_message("No products found.", ephemeral=True)

        lines = []
        for p in products[:20]:
            stock_txt = "♾️" if p["stock"] < 0 else str(p["stock"])
            lines.append(f"**#{p['id']}** {p['badge_emoji']} **{p['title']}** — `{currency}{p['price']:,.2f}` (Stock: `{stock_txt}`)")

        embed = discord.Embed(
            title=f"🛍️ {cfg.get('brand_name', 'Lootkhoj Store')} — Catalog",
            description="\n".join(lines),
            color=cfg["theme_color"],
        )
        apply_brand_footer(embed, cfg)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @product_group.command(name="search", description="Search products by keyword.")
    async def product_search(self, interaction: discord.Interaction, query: str):
        products = await self.bot.db.search_products(interaction.guild_id, query)
        cfg = await self.bot.db.get_guild_config(interaction.guild_id)
        currency = cfg.get("currency_symbol", "৳")

        if not products:
            return await interaction.response.send_message(
                f"🔍 No products matched `{query}`.", ephemeral=True
            )

        lines = [
            f"**#{p['id']}** {p['badge_emoji']} **{p['title']}** — `{currency}{p['price']:,.2f}`"
            for p in products[:15]
        ]
        embed = discord.Embed(
            title=f"🔍 Search Results for '{query}'",
            description="\n".join(lines),
            color=cfg["theme_color"],
        )
        apply_brand_footer(embed, cfg)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @commands.Cog.listener("on_interaction")
    async def handle_product_buttons(self, interaction: discord.Interaction):
        if interaction.type != discord.InteractionType.component:
            return
        cid = (interaction.data or {}).get("custom_id", "")
        if cid.startswith("lk_buy:"):
            pid = int(cid.split(":")[1])
            product = await self.bot.db.get_product(pid, interaction.guild_id)
            if not product or not product["is_active"] or product["stock"] == 0:
                return await interaction.response.send_message(
                    "❌ This product is currently out of stock or unavailable.", ephemeral=True
                )
            cfg = await self.bot.db.get_guild_config(interaction.guild_id)
            from cogs.orders import OrderModal
            await interaction.response.send_modal(OrderModal(self.bot, product, cfg))

        elif cid.startswith("lk_details:"):
            pid = int(cid.split(":")[1])
            product = await self.bot.db.get_product(pid, interaction.guild_id)
            if not product:
                return await interaction.response.send_message("❌ Product no longer exists.", ephemeral=True)
            cfg = await self.bot.db.get_guild_config(interaction.guild_id)
            embed = build_product_details_embed(product, cfg)
            await interaction.response.send_message(embed=embed, ephemeral=True)

        elif cid.startswith("lk_stock:"):
            pid = int(cid.split(":")[1])
            product = await self.bot.db.get_product(pid, interaction.guild_id)
            if not product:
                return await interaction.response.send_message("❌ Product no longer exists.", ephemeral=True)
            cfg = await self.bot.db.get_guild_config(interaction.guild_id)
            embed = build_product_embed(product, cfg)
            avail = bool(product["is_active"] and (product["stock"] != 0))
            await interaction.response.edit_message(
                embed=embed, view=make_product_card_view(product["id"], cfg, avail)
            )


async def setup(bot):
    await bot.add_cog(ProductsCog(bot))

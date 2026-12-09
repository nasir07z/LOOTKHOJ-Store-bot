import io
import time
import discord
from discord import app_commands
from discord.ext import commands
from datetime import datetime, timezone
from config import ORDER_STATUSES, PRODUCT_CATEGORIES
from utils.embeds import build_order_embed, build_product_embed, build_feedback_embed, apply_brand_footer
from utils.transcripts import generate_html_transcript_bytes
from cogs.products import make_product_card_view

# Cooldown tracker for Ping Staff: {channel_id: last_ping_timestamp}
PING_COOLDOWNS: dict[int, float] = {}
PING_COOLDOWN_SECONDS = 300


class DMFeedbackCommentModal(discord.ui.Modal):
    comment = discord.ui.TextInput(
        label="Write a short review (optional)",
        style=discord.TextStyle.paragraph,
        required=False,
        placeholder="Fast delivery, trusted store! (Leave blank to submit star rating only)",
        max_length=1000,
    )

    def __init__(self, bot, guild_id: int, order_id: int, stars: int, dm_message: discord.Message = None):
        super().__init__(title=f"Rate Order #{order_id} ({stars}/5 ⭐)")
        self.bot = bot
        self.guild_id = guild_id
        self.order_id = order_id
        self.stars = stars
        self.dm_message = dm_message

    async def on_submit(self, interaction: discord.Interaction):
        order = await self.bot.db.get_order(self.order_id, self.guild_id)
        if not order:
            return await interaction.response.send_message("❌ Order record not found.", ephemeral=True)
        if order.get("rated"):
            return await interaction.response.send_message("✅ You have already rated this order!", ephemeral=True)

        guild = self.bot.get_guild(self.guild_id)
        if not guild:
            return await interaction.response.send_message("❌ Server not found.", ephemeral=True)

        cfg = await self.bot.db.get_guild_config(self.guild_id)
        comment_str = self.comment.value.strip() or f"Verified {self.stars}/5 star rating for Order #{self.order_id}."

        await self.bot.db.update_order(self.order_id, rated=1)
        await self.bot.db.add_feedback(
            guild_id=self.guild_id,
            user_id=interaction.user.id,
            feedback_type="product",
            target_name=order["product_title"],
            rating=self.stars,
            comment=comment_str,
            custom_emoji=cfg.get("emoji_star", "⭐"),
        )

        embed = build_feedback_embed(
            feedback_type="product",
            target_name=order["product_title"],
            rating=self.stars,
            comment=comment_str,
            user=interaction.user,
            cfg=cfg,
        )
        embed.set_footer(text=f"{cfg.get('brand_name', 'Lootkhoj Store')} • Verified Purchase (Order #{self.order_id})")

        ch_id = cfg["channels"].get("product_reviews") or cfg["channels"].get("store_reviews")
        target_ch = guild.get_channel(ch_id) if ch_id else None
        if target_ch:
            try:
                await target_ch.send(embed=embed)
            except Exception:
                pass

        if self.dm_message:
            try:
                disabled_view = DMOrderRatingView(self.guild_id, self.order_id, disabled=True)
                await self.dm_message.edit(view=disabled_view)
            except Exception:
                pass

        await interaction.response.send_message(
            f"✅ Thank you! Your **{self.stars}⭐** review for **{order['product_title']}** (Order `#{self.order_id}`) has been submitted!",
            ephemeral=True,
        )


class DMOrderRatingView(discord.ui.View):
    def __init__(self, guild_id: int, order_id: int, disabled: bool = False):
        super().__init__(timeout=None)
        for stars in range(1, 6):
            self.add_item(
                discord.ui.Button(
                    label=f"{stars} ★",
                    style=discord.ButtonStyle.success if stars >= 4 else (
                        discord.ButtonStyle.primary if stars == 3 else discord.ButtonStyle.secondary
                    ),
                    custom_id=f"lk_rate:{guild_id}:{order_id}:{stars}",
                    disabled=disabled,
                )
            )


class OrderModal(discord.ui.Modal, title="Place Your Order"):
    quantity = discord.ui.TextInput(
        label="Quantity",
        default="1",
        max_length=10,
    )
    payment_method = discord.ui.TextInput(
        label="Payment Method",
        placeholder="bKash / Nagad / Rocket / Binance Pay",
        max_length=80,
    )
    customer_note = discord.ui.TextInput(
        label="Game UID / Email / Delivery Note (optional)",
        style=discord.TextStyle.paragraph,
        required=False,
        placeholder="Enter your account ID, email, or any instructions...",
        max_length=500,
    )

    def __init__(self, bot, product: dict, cfg: dict):
        super().__init__()
        self.bot = bot
        self.product = product
        self.cfg = cfg
        if cfg.get("payment_methods"):
            self.payment_method.placeholder = cfg["payment_methods"][:100]

    async def on_submit(self, interaction: discord.Interaction):
        try:
            qty = int(self.quantity.value.strip())
            if qty <= 0:
                raise ValueError
        except ValueError:
            return await interaction.response.send_message(
                "❌ Quantity must be a positive whole number.", ephemeral=True
            )

        stock = int(self.product["stock"])
        if stock >= 0 and qty > stock:
            return await interaction.response.send_message(
                f"❌ Only `{stock}` in stock! Please enter a smaller quantity.", ephemeral=True
            )

        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        cfg = self.cfg

        base_price = float(self.product["price"])
        discount = int(self.product.get("discount_percent") or 0)
        unit_price = round(base_price * (100 - discount) / 100, 2)
        total_price = round(unit_price * qty, 2)

        cat_id = cfg["channels"].get("support_category")
        category = guild.get_channel(cat_id) if cat_id else None
        staff_role = guild.get_role(cfg["staff_role_id"]) if cfg.get("staff_role_id") else None

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, attach_files=True, read_message_history=True
            ),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True),
        }
        if staff_role:
            overwrites[staff_role] = discord.PermissionOverwrite(
                view_channel=True, send_messages=True, manage_messages=True
            )

        order_id = await self.bot.db.create_order(
            guild_id=guild.id,
            user_id=interaction.user.id,
            product_id=self.product["id"],
            product_title=self.product["title"],
            quantity=qty,
            total_price=total_price,
            payment_method=self.payment_method.value.strip(),
            customer_note=self.customer_note.value.strip(),
        )

        safe_name = "".join(c for c in interaction.user.name.lower() if c.isalnum())[:12] or "user"
        ch = await guild.create_text_channel(
            name=f"order-{order_id}-{safe_name}",
            category=category,
            overwrites=overwrites,
            reason=f"Order #{order_id} by {interaction.user}",
        )
        await self.bot.db.update_order(order_id, channel_id=ch.id)
        order = await self.bot.db.get_order(order_id)

        embed = build_order_embed(order, self.product, cfg, interaction.user)
        staff_ping = staff_role.mention if staff_role else "@Staff"
        await ch.send(
            content=f"{interaction.user.mention} | {staff_ping} — New Order Created!",
            embed=embed,
            view=OrderTicketView(self.bot),
        )

        await interaction.followup.send(
            f"✅ Order **#{order_id}** created! Head over to {ch.mention} to complete payment.",
            ephemeral=True,
        )


class QuickBuyByIdModal(discord.ui.Modal, title="Buy Product by ID"):
    product_id = discord.ui.TextInput(label="Product ID (e.g. 1)", placeholder="1", max_length=10)

    def __init__(self, bot):
        super().__init__()
        self.bot = bot

    async def on_submit(self, interaction: discord.Interaction):
        try:
            pid = int(self.product_id.value.strip().lstrip("#"))
        except ValueError:
            return await interaction.response.send_message("❌ Invalid Product ID.", ephemeral=True)
        product = await self.bot.db.get_product(pid, interaction.guild_id)
        if not product or not product["is_active"] or product["stock"] == 0:
            return await interaction.response.send_message(
                "❌ Product not found or out of stock.", ephemeral=True
            )
        cfg = await self.bot.db.get_guild_config(interaction.guild_id)
        await interaction.response.send_modal(OrderModal(self.bot, product, cfg))


class OrderStatusSelect(discord.ui.Select):
    def __init__(self, bot, order_id: int):
        self.bot = bot
        self.order_id = order_id
        options = [
            discord.SelectOption(label=label, value=key)
            for key, label in ORDER_STATUSES.items()
            if key != "completed"
        ]
        super().__init__(placeholder="Select new order status...", options=options)

    async def callback(self, interaction: discord.Interaction):
        new_status = self.values[0]
        await self.bot.db.update_order(self.order_id, status=new_status, claimed_by=interaction.user.id)
        order = await self.bot.db.get_order(self.order_id)
        product = await self.bot.db.get_product(order["product_id"])
        cfg = await self.bot.db.get_guild_config(interaction.guild_id)
        embed = build_order_embed(order, product, cfg)
        await interaction.response.send_message(
            f"🔄 Order **#{self.order_id}** status updated to **{ORDER_STATUSES[new_status]}** by {interaction.user.mention}.",
            embed=embed,
        )


class QuickBuyProductSelect(discord.ui.Select):
    def __init__(self, bot, products: list[dict], cfg: dict):
        self.bot = bot
        self.cfg = cfg
        currency = cfg.get("currency_symbol", "৳")
        options = []
        for p in products[:25]:
            base = float(p["price"])
            disc = int(p.get("discount_percent") or 0)
            eff = round(base * (100 - disc) / 100, 2)
            price_str = f"{currency}{eff:g}" + (f" (-{disc}%)" if disc else "")
            stock_str = "Unlimited" if p["stock"] < 0 else f"{p['stock']} left"
            options.append(
                discord.SelectOption(
                    label=f"{p['title']}"[:100],
                    description=f"{price_str} • Stock: {stock_str} • ID #{p['id']}"[:100],
                    value=str(p["id"]),
                )
            )
        super().__init__(placeholder="Select a product to buy...", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        pid = int(self.values[0])
        product = await self.bot.db.get_product(pid, interaction.guild_id)
        if not product or not product["is_active"] or product["stock"] == 0:
            return await interaction.response.send_message(
                "❌ This product is no longer available or out of stock.", ephemeral=True
            )
        cfg = await self.bot.db.get_guild_config(interaction.guild_id)
        await interaction.response.send_modal(OrderModal(self.bot, product, cfg))


class QuickBuyCatalogView(discord.ui.View):
    def __init__(self, bot, products: list[dict], cfg: dict):
        super().__init__(timeout=180)
        self.bot = bot
        self.add_item(QuickBuyProductSelect(bot, products, cfg))

    @discord.ui.button(label="Enter ID Manually", style=discord.ButtonStyle.secondary, emoji="🔢")
    async def manual_id(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(QuickBuyByIdModal(self.bot))


class OrderPanelView(discord.ui.View):
    def __init__(self, bot):
        super().__init__(timeout=None)
        self.bot = bot

    @discord.ui.button(
        label="Quick Buy",
        style=discord.ButtonStyle.success,
        emoji="🛒",
        custom_id="lk_order_panel:buy",
    )
    async def quick_buy(self, interaction: discord.Interaction, button: discord.ui.Button):
        products = await self.bot.db.list_products(interaction.guild_id, active_only=True)
        available = [p for p in products if p["stock"] != 0]
        if not available:
            return await interaction.response.send_message(
                "❌ No products are currently in stock. Please check back soon!", ephemeral=True
            )
        cfg = await self.bot.db.get_guild_config(interaction.guild_id)
        currency = cfg.get("currency_symbol", "৳")
        lines = []
        for p in available[:25]:
            base = float(p["price"])
            disc = int(p.get("discount_percent") or 0)
            eff = round(base * (100 - disc) / 100, 2)
            stock_txt = "♾️ Unlimited" if p["stock"] < 0 else f"`{p['stock']}`"
            lines.append(f"{p.get('badge_emoji') or '✨'} **{p['title']}** — `{currency}{eff:g}` • Stock: {stock_txt}")
        embed = discord.Embed(
            title="🛒 Quick Buy — Available Products",
            description="Choose a product from the dropdown menu below to place your order:\n\n" + "\n".join(lines),
            color=cfg.get("theme_color", 0x7C3AED),
        )
        apply_brand_footer(embed, cfg, extra="Select a product below")
        await interaction.response.send_message(
            embed=embed,
            view=QuickBuyCatalogView(self.bot, available, cfg),
            ephemeral=True,
        )

    @discord.ui.button(
        label="My Order Status",
        style=discord.ButtonStyle.primary,
        emoji="📦",
        custom_id="lk_order_panel:status",
    )
    async def my_orders(self, interaction: discord.Interaction, button: discord.ui.Button):
        orders = await self.bot.db.list_user_orders(interaction.guild_id, interaction.user.id)
        cfg = await self.bot.db.get_guild_config(interaction.guild_id)
        if not orders:
            return await interaction.response.send_message(
                "You haven't placed any orders yet.", ephemeral=True
            )
        lines = [
            f"**#{o['id']}** — {o['product_title']} (x{o['quantity']}) • {ORDER_STATUSES.get(o['status'], o['status'])}"
            for o in orders
        ]
        embed = discord.Embed(
            title="📦 Your Recent Orders",
            description="\n".join(lines),
            color=cfg["theme_color"],
        )
        apply_brand_footer(embed, cfg)
        await interaction.response.send_message(embed=embed, ephemeral=True)


class OrderTicketView(discord.ui.View):
    def __init__(self, bot):
        super().__init__(timeout=None)
        self.bot = bot

    def _is_staff(self, interaction: discord.Interaction, cfg: dict) -> bool:
        if interaction.user.guild_permissions.administrator:
            return True
        staff_id = cfg.get("staff_role_id")
        return bool(staff_id and any(r.id == staff_id for r in interaction.user.roles))

    @discord.ui.button(
        label="Ping Staff",
        style=discord.ButtonStyle.secondary,
        emoji="🔔",
        custom_id="lk_order:ping_staff",
    )
    async def ping_staff(self, interaction: discord.Interaction, button: discord.ui.Button):
        now = time.time()
        last = PING_COOLDOWNS.get(interaction.channel_id, 0)
        if now - last < PING_COOLDOWN_SECONDS:
            rem = int(PING_COOLDOWN_SECONDS - (now - last))
            return await interaction.response.send_message(
                f"⏳ Please wait `{rem}s` before pinging staff again.", ephemeral=True
            )
        PING_COOLDOWNS[interaction.channel_id] = now
        cfg = await self.bot.db.get_guild_config(interaction.guild_id)
        staff_role = interaction.guild.get_role(cfg["staff_role_id"]) if cfg.get("staff_role_id") else None
        mention = staff_role.mention if staff_role else "@here"
        await interaction.response.send_message(
            f"🔔 {mention} — {interaction.user.mention} is requesting staff attention!"
        )

    @discord.ui.button(
        label="Complete Order",
        style=discord.ButtonStyle.success,
        emoji="✅",
        custom_id="lk_order:complete",
    )
    async def complete_order(self, interaction: discord.Interaction, button: discord.ui.Button):
        cfg = await self.bot.db.get_guild_config(interaction.guild_id)
        if not self._is_staff(interaction, cfg):
            return await interaction.response.send_message(
                "❌ Only staff members can complete orders.", ephemeral=True
            )

        order = await self.bot.db.get_order_by_channel(interaction.channel_id)
        if not order:
            return await interaction.response.send_message("❌ Order record not found.", ephemeral=True)
        if order["status"] == "completed":
            return await interaction.response.send_message("✅ This order is already completed.", ephemeral=True)

        await interaction.response.defer()
        await self.bot.db.update_order(
            order["id"],
            status="completed",
            claimed_by=interaction.user.id,
            completed_at=datetime.now(timezone.utc),
        )

        product = await self.bot.db.get_product(order["product_id"])
        if product and product["stock"] > 0:
            new_stock = max(0, product["stock"] - order["quantity"])
            await self.bot.db.update_product(product["id"], interaction.guild_id, stock=new_stock)
            product = await self.bot.db.get_product(product["id"])
            if product.get("highlight_channel_id") and product.get("highlight_message_id"):
                hch = interaction.guild.get_channel(product["highlight_channel_id"])
                if hch:
                    try:
                        hmsg = await hch.fetch_message(product["highlight_message_id"])
                        avail = bool(product["is_active"] and (product["stock"] != 0))
                        await hmsg.edit(
                            embed=build_product_embed(product, cfg),
                            view=make_product_card_view(product["id"], cfg, avail),
                        )
                    except Exception:
                        pass

        customer = interaction.guild.get_member(order["user_id"])
        if customer and cfg.get("customer_role_id"):
            c_role = interaction.guild.get_role(cfg["customer_role_id"])
            if c_role and c_role not in customer.roles:
                try:
                    await customer.add_roles(c_role, reason=f"Completed Order #{order['id']}")
                except Exception:
                    pass

        updated_order = await self.bot.db.get_order(order["id"])
        embed = build_order_embed(updated_order, product, cfg, customer)
        await interaction.followup.send(
            content=f"🎉 Order **#{order['id']}** marked as **Completed** by {interaction.user.mention}!",
            embed=embed,
        )

        log_id = cfg["channels"].get("order_logs")
        if log_id:
            log_ch = interaction.guild.get_channel(log_id)
            if log_ch:
                await log_ch.send(embed=embed)

        if customer:
            try:
                await customer.send(
                    f"🎉 Your order **#{order['id']}** ({order['product_title']}) in **{interaction.guild.name}** is completed!",
                    embed=embed,
                )
                rate_embed = discord.Embed(
                    title=f"{cfg.get('emoji_star', '⭐')} Rate Your Order #{order['id']}",
                    description=(
                        f"Thanks for shopping at **{cfg.get('brand_name', interaction.guild.name)}**!\n"
                        f"How was your experience with **{order['product_title']}**?\n\n"
                        "Tap a star rating below (**1–5**) to submit your verified review!"
                    ),
                    color=cfg.get("theme_color", 0x7C3AED),
                )
                apply_brand_footer(rate_embed, cfg, extra="Tap 1★ to 5★ below")
                await customer.send(
                    embed=rate_embed,
                    view=DMOrderRatingView(interaction.guild_id, order["id"]),
                )
            except Exception:
                pass

    @discord.ui.button(
        label="Update Status",
        style=discord.ButtonStyle.primary,
        emoji="🔄",
        custom_id="lk_order:status",
    )
    async def update_status(self, interaction: discord.Interaction, button: discord.ui.Button):
        cfg = await self.bot.db.get_guild_config(interaction.guild_id)
        if not self._is_staff(interaction, cfg):
            return await interaction.response.send_message(
                "❌ Only staff members can update order status.", ephemeral=True
            )
        order = await self.bot.db.get_order_by_channel(interaction.channel_id)
        if not order:
            return await interaction.response.send_message("❌ Order record not found.", ephemeral=True)
        view = discord.ui.View(timeout=60)
        view.add_item(OrderStatusSelect(self.bot, order["id"]))
        await interaction.response.send_message("Choose the new status:", view=view, ephemeral=True)

    @discord.ui.button(
        label="Close Order",
        style=discord.ButtonStyle.danger,
        emoji="🔒",
        custom_id="lk_order:close",
    )
   @discord.ui.button(
        label="Close Order",
        style=discord.ButtonStyle.danger,
        emoji="🔒",
        custom_id="lk_order:close",
    )
    async def close_order(self, interaction: discord.Interaction, button: discord.ui.Button):
        cfg = await self.bot.db.get_guild_config(interaction.guild_id)
        order = await self.bot.db.get_order_by_channel(interaction.channel_id)
        if not self._is_staff(interaction, cfg) and (not order or order["user_id"] != interaction.user.id):
            return await interaction.response.send_message("❌ Permission denied.", ephemeral=True)

        await interaction.response.send_message("🔒 Generating HTML transcript & closing order channel...")
        order_label = f"Order #{order['id']}" if order else interaction.channel.name
        brand_name = cfg.get("brand_name") or interaction.guild.name
        raw_html = await generate_html_transcript_bytes(
            interaction.channel,
            title=f"{order_label} — Transaction Record",
            subtitle=f"{brand_name} • Official Deal Transcript",
        )
        filename = f"transcript-{interaction.channel.name}.html"

        is_completed = bool(order and order.get("status") == "completed")
        status_line = "✅ Completed" if is_completed else f"🔒 Closed ({ORDER_STATUSES.get(order['status'], order['status']) if order else 'Closed'})"
        embed_color = 0x22C55E if is_completed else cfg.get("theme_color", 0x7C3AED)

        customer = interaction.guild.get_member(order["user_id"]) if order else None
        handler = interaction.guild.get_member(order["claimed_by"]) if (order and order.get("claimed_by")) else None
        product = await self.bot.db.get_product(order["product_id"]) if order else None
        cat_key = product["category"] if product else ""
        cat_label = PRODUCT_CATEGORIES.get(cat_key, {}).get("label", cat_key or "Store Item")
        currency = cfg.get("currency_symbol", "৳")

        opened_ts = int((order["created_at"] if order and order.get("created_at") else interaction.channel.created_at).timestamp())
        closed_ts = int(datetime.now(timezone.utc).timestamp())

        client_str = f"{customer.mention} • `{customer.id}`" if customer else (f"<@{order['user_id']}> • `{order['user_id']}`" if order else "Unknown")
        handler_str = f"{handler.mention} • `{handler.id}`" if handler else f"{interaction.user.mention} • `{interaction.user.id}`"

        desc_parts = [
            "**👥 Participants**",
            f"**Client:** {client_str}",
            f"**Handler:** {handler_str}",
            f"**Closed by:** {interaction.user.mention}",
            "",
            "**💎 Deal**",
            f"**Category:** {cat_label}",
            f"**Product:** {order['product_title'] if order else 'N/A'}",
            f"**Quantity:** `{order['quantity'] if order else 1}`",
            f"**Payment:** {order['payment_method'] if order else 'N/A'} (`{currency}{order['total_price']:,.2f}`)" if order else "**Payment:** N/A",
            "",
            "**🎫 Ticket**",
            f"**Status:** {status_line}",
            f"**Order ID:** `#{order['id']}`" if order else f"**Channel:** `{interaction.channel.name}`",
            f"**Opened:** <t:{opened_ts}:f>",
            f"**Closed:** <t:{closed_ts}:f>",
            "",
            "**📄 Transcript**",
            "Open or download the HTML file below.",
        ]

        summary_embed = discord.Embed(
            title="🟢 Transaction completed" if is_completed else "🔒 Order Transcript",
            description="\n".join(desc_parts),
            color=embed_color,
        )
        guild_icon = interaction.guild.icon.url if interaction.guild.icon else None
        summary_embed.set_author(name=f"{brand_name} • Transcript", icon_url=guild_icon)
        if customer:
            summary_embed.set_thumbnail(url=customer.display_avatar.url)
        if cfg.get("banner_url") and (cfg["banner_url"].startswith("http://") or cfg["banner_url"].startswith("https://")):
            summary_embed.set_image(url=cfg["banner_url"])
        apply_brand_footer(summary_embed, cfg, extra="Official Deal Record")

        log_id = cfg["channels"].get("order_logs")
        if log_id:
            log_ch = interaction.guild.get_channel(log_id)
            if log_ch:
                await log_ch.send(
                    embed=summary_embed,
                    file=discord.File(io.BytesIO(raw_html), filename=filename),
                )

        if customer:
            try:
                await customer.send(
                    embed=summary_embed,
                    file=discord.File(io.BytesIO(raw_html), filename=filename),
                )
            except Exception:
                pass

        await interaction.channel.delete(reason=f"Order closed by {interaction.user}")


class OrdersCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        if interaction.type != discord.InteractionType.component:
            return
        cid = (interaction.data or {}).get("custom_id", "")
        if not cid.startswith("lk_rate:"):
            return
        try:
            _, guild_id_s, order_id_s, stars_s = cid.split(":")
            guild_id = int(guild_id_s)
            order_id = int(order_id_s)
            stars = int(stars_s)
        except Exception:
            return

        order = await self.bot.db.get_order(order_id, guild_id)
        if not order:
            return await interaction.response.send_message("❌ Order not found.", ephemeral=True)
        if order.get("rated"):
            return await interaction.response.send_message(
                "✅ You have already submitted a rating for this order!", ephemeral=True
            )
        if order["user_id"] != interaction.user.id:
            return await interaction.response.send_message("❌ This rating prompt is not for your account.", ephemeral=True)

        await interaction.response.send_modal(
            DMFeedbackCommentModal(self.bot, guild_id, order_id, stars, interaction.message)
        )

    order_group = app_commands.Group(name="order", description="Order management & status lookup")

    @order_group.command(name="status", description="Check the status of an order by Order ID.")
    async def order_status(self, interaction: discord.Interaction, order_id: int):
        order = await self.bot.db.get_order(order_id, interaction.guild_id)
        if not order:
            return await interaction.response.send_message("❌ Order not found.", ephemeral=True)
        cfg = await self.bot.db.get_guild_config(interaction.guild_id)
        if order["user_id"] != interaction.user.id and not interaction.user.guild_permissions.manage_guild:
            return await interaction.response.send_message(
                "❌ You can only view your own orders.", ephemeral=True
            )
        product = await self.bot.db.get_product(order["product_id"])
        embed = build_order_embed(order, product, cfg)
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot):
    await bot.add_cog(OrdersCog(bot))

import time
import discord
from discord import app_commands
from discord.ext import commands
from datetime import datetime, timezone
from config import ORDER_STATUSES
from utils.embeds import build_order_embed, build_product_embed, apply_brand_footer
from utils.transcripts import generate_transcript_file
from cogs.products import make_product_card_view

# Cooldown tracker for Ping Staff: {channel_id: last_ping_timestamp}
PING_COOLDOWNS: dict[int, float] = {}
PING_COOLDOWN_SECONDS = 300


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

        # Determine category for order channel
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


class OrderPanelView(discord.ui.View):
    def __init__(self, bot):
        super().__init__(timeout=None)
        self.bot = bot

    @discord.ui.button(
        label="Quick Buy (By ID)",
        style=discord.ButtonStyle.success,
        emoji="🛒",
        custom_id="lk_order_panel:buy",
    )
    async def quick_buy(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(QuickBuyByIdModal(self.bot))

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

        # Decrement product stock & sync highlighted message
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

        # Assign Verified Customer role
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

        # Log to order-logs
        log_id = cfg["channels"].get("order_logs")
        if log_id:
            log_ch = interaction.guild.get_channel(log_id)
            if log_ch:
                await log_ch.send(embed=embed)

        # DM receipt
        if customer:
            try:
                await customer.send(
                    f"🎉 Your order **#{order['id']}** ({order['product_title']}) in **{interaction.guild.name}** is completed! "
                    "Don't forget to leave a review in the feedback channel ⭐",
                    embed=embed,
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
    async def close_order(self, interaction: discord.Interaction, button: discord.ui.Button):
        cfg = await self.bot.db.get_guild_config(interaction.guild_id)
        order = await self.bot.db.get_order_by_channel(interaction.channel_id)
        if not self._is_staff(interaction, cfg) and (not order or order["user_id"] != interaction.user.id):
            return await interaction.response.send_message("❌ Permission denied.", ephemeral=True)

        await interaction.response.send_message("🔒 Generating transcript & closing order channel...")
        transcript = await generate_transcript_file(
            interaction.channel, f"Order #{order['id'] if order else 'Unknown'}"
        )
        log_id = cfg["channels"].get("order_logs")
        if log_id:
            log_ch = interaction.guild.get_channel(log_id)
            if log_ch:
                await log_ch.send(
                    content=f"📋 Transcript for {interaction.channel.name} (Closed by {interaction.user.mention})",
                    file=transcript,
                )
        await interaction.channel.delete(reason=f"Order closed by {interaction.user}")


class OrdersCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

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

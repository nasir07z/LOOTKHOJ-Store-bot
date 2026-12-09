import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional
from config import PRODUCT_CATEGORIES
from utils.embeds import apply_brand_footer, is_valid_url


class CustomEmbedModal(discord.ui.Modal, title="Create Custom High-Quality Embed"):
    embed_title = discord.ui.TextInput(
        label="Title (supports custom/GIF emojis)",
        placeholder="<a:fire:123456> Special Announcement!",
        max_length=256,
    )
    description = discord.ui.TextInput(
        label="Long Description (emojis & markdown supported)",
        style=discord.TextStyle.paragraph,
        placeholder="Write your detailed announcement, rules, or promo here...",
        max_length=4000,
    )
    thumbnail_url = discord.ui.TextInput(
        label="Icon / Thumbnail URL (optional)",
        required=False,
        placeholder="https://...",
    )
    image_url = discord.ui.TextInput(
        label="Banner / Product Image URL (optional)",
        required=False,
        placeholder="https://...",
    )
    color_hex = discord.ui.TextInput(
        label="Hex Color (optional, e.g. #7C3AED)",
        required=False,
        max_length=10,
        placeholder="#7C3AED",
    )

    def __init__(self, bot, target_channel: discord.TextChannel, cfg: dict):
        super().__init__()
        self.bot = bot
        self.target_channel = target_channel
        self.cfg = cfg

    async def on_submit(self, interaction: discord.Interaction):
        color = self.cfg.get("theme_color", 0x7C3AED)
        if self.color_hex.value:
            try:
                color = int(self.color_hex.value.strip().lstrip("#"), 16)
            except ValueError:
                pass

        embed = discord.Embed(
            title=self.embed_title.value,
            description=self.description.value,
            color=color,
        )
        if is_valid_url(self.thumbnail_url.value):
            embed.set_thumbnail(url=self.thumbnail_url.value.strip())
        if is_valid_url(self.image_url.value):
            embed.set_image(url=self.image_url.value.strip())
        apply_brand_footer(embed, self.cfg)

        await self.target_channel.send(embed=embed)
        await interaction.response.send_message(
            f"✅ Custom embed posted in {self.target_channel.mention}!", ephemeral=True
        )


class SetupCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(
        name="setup-store",
        description="Auto-setup the complete Lootkhoj Store server (categories, channels, roles & panels).",
    )
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.describe(
        brand_name="Your store name (default: Lootkhoj Store)",
        currency_symbol="Currency symbol (e.g. ৳, $, ₹)",
        staff_role="Existing Staff role (leave empty to auto-create)",
        customer_role="Existing Verified Customer role (leave empty to auto-create)",
    )
    async def setup_store(
        self,
        interaction: discord.Interaction,
        brand_name: Optional[str] = "Lootkhoj Store",
        currency_symbol: Optional[str] = "৳",
        staff_role: Optional[discord.Role] = None,
        customer_role: Optional[discord.Role] = None,
    ):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild

        if not staff_role:
            staff_role = discord.utils.get(guild.roles, name="Lootkhoj Staff") or await guild.create_role(
                name="Lootkhoj Staff",
                color=discord.Color.purple(),
                hoist=True,
                reason="Lootkhoj Store Auto-Setup",
            )

        if not customer_role:
            customer_role = discord.utils.get(guild.roles, name="Verified Customer") or await guild.create_role(
                name="Verified Customer",
                color=discord.Color.green(),
                hoist=True,
                reason="Lootkhoj Store Auto-Setup",
            )

        everyone = guild.default_role
        readonly_overwrites = {
            everyone: discord.PermissionOverwrite(view_channel=True, send_messages=False, add_reactions=True),
            staff_role: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_messages=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True),
        }
        staff_only_overwrites = {
            everyone: discord.PermissionOverwrite(view_channel=False),
            staff_role: discord.PermissionOverwrite(view_channel=True, send_messages=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True),
        }

        channels_map = {}

        store_cat = await guild.create_category(f"🏪 {brand_name.upper()}", overwrites=readonly_overwrites)
        channels_map["store_category"] = store_cat.id
        ann_ch = await store_cat.create_text_channel("📢・announcements")
        channels_map["announcements"] = ann_ch.id

        for key, info in PRODUCT_CATEGORIES.items():
            ch = await store_cat.create_text_channel(info["channel_name"])
            channels_map[f"cat_{key}"] = ch.id

        support_cat = await guild.create_category("🎫 SUPPORT & ORDERS", overwrites=readonly_overwrites)
        channels_map["support_category"] = support_cat.id
        order_panel_ch = await support_cat.create_text_channel("🛍️・order-panel")
        support_panel_ch = await support_cat.create_text_channel("🎧・customer-support")
        vc_wait = await support_cat.create_voice_channel(
            "🔊・VC Support Waiting",
            overwrites={
                everyone: discord.PermissionOverwrite(view_channel=True, connect=True, speak=True),
                staff_role: discord.PermissionOverwrite(view_channel=True, connect=True, move_members=True),
            },
        )
        channels_map["order_panel"] = order_panel_ch.id
        channels_map["customer_support"] = support_panel_ch.id
        channels_map["vc_support_waiting"] = vc_wait.id

        fb_cat = await guild.create_category("⭐ FEEDBACK & REVIEWS", overwrites=readonly_overwrites)
        channels_map["feedback_category"] = fb_cat.id
        prod_rev = await fb_cat.create_text_channel("🌟・product-reviews")
        staff_rev = await fb_cat.create_text_channel("🛡️・staff-reviews")
        store_rev = await fb_cat.create_text_channel("🏬・store-reviews")
        submit_fb = await fb_cat.create_text_channel("✍️・submit-feedback")
        channels_map["product_reviews"] = prod_rev.id
        channels_map["staff_reviews"] = staff_rev.id
        channels_map["store_reviews"] = store_rev.id
        channels_map["submit_feedback"] = submit_fb.id

        logs_cat = await guild.create_category("🔐 STAFF & LOGS", overwrites=staff_only_overwrites)
        channels_map["logs_category"] = logs_cat.id
        order_logs = await logs_cat.create_text_channel("📋・order-logs")
        ticket_logs = await logs_cat.create_text_channel("🎫・ticket-logs")
        antinuke_logs = await logs_cat.create_text_channel("🛡️・antinuke-logs")
        mod_logs = await logs_cat.create_text_channel("🔨・mod-logs")
        welcome_logs = await logs_cat.create_text_channel("👋・welcome-logs")
        channels_map["order_logs"] = order_logs.id
        channels_map["ticket_logs"] = ticket_logs.id
        channels_map["antinuke_logs"] = antinuke_logs.id
        channels_map["mod_logs"] = mod_logs.id
        channels_map["welcome_logs"] = welcome_logs.id

        await self.bot.db.update_guild_config(
            guild.id,
            brand_name=brand_name,
            currency_symbol=currency_symbol,
            staff_role_id=staff_role.id,
            customer_role_id=customer_role.id,
            footer_text=f"{brand_name} • Fast, Trusted & Instant Delivery",
            channels=channels_map,
        )
        await self.bot.db.update_antinuke(guild.id, log_channel_id=antinuke_logs.id)
        cfg = await self.bot.db.get_guild_config(guild.id)

        from cogs.orders import OrderPanelView
        order_embed = discord.Embed(
            title=f"🛍️ {brand_name} — Order Center",
            description=(
                "Browse our category channels and click **🛒 Buy Now** on any highlighted product, "
                "or use the buttons below to place a quick order by Product ID or check your existing order status!"
            ),
            color=cfg["theme_color"],
        )
        apply_brand_footer(order_embed, cfg)
        await order_panel_ch.send(embed=order_embed, view=OrderPanelView(self.bot))

        from cogs.support import SupportPanelView
        support_embed = discord.Embed(
            title=f"🎧 {brand_name} — Customer & VC Support",
            description=(
                "Need help with an order, payment, or product? Open a ticket below:\n\n"
                "• **🎫 Customer Support** — Private text ticket with staff & ping option.\n"
                "• **🎙️ VC Support** — Request live voice assistance & join **🔊・VC Support Waiting**."
            ),
            color=cfg["theme_color"],
        )
        apply_brand_footer(support_embed, cfg)
        await support_panel_ch.send(embed=support_embed, view=SupportPanelView(self.bot))

        from cogs.feedback import FeedbackPanelView
        fb_embed = discord.Embed(
            title=f"⭐ {brand_name} — Share Your Feedback",
            description=(
                "Your feedback helps us grow! Choose what you'd like to review:\n\n"
                "• **📦 Review Product** — Rate a product you purchased.\n"
                "• **🛡️ Review Staff** — Rate the staff member who helped you.\n"
                "• **🏬 Review Store** — Share your overall experience with our store."
            ),
            color=cfg["theme_color"],
        )
        apply_brand_footer(fb_embed, cfg)
        await submit_fb.send(embed=fb_embed, view=FeedbackPanelView(self.bot))

        summary = discord.Embed(
            title="✅ Store Auto-Setup Complete!",
            description=(
                f"**{brand_name}** has been configured with all categories, channels, roles, and interactive panels.\n\n"
                f"• **Staff Role:** {staff_role.mention}\n"
                f"• **Customer Role:** {customer_role.mention}\n"
                f"• **Order Panel:** {order_panel_ch.mention}\n"
                f"• **Support Panel:** {support_panel_ch.mention}\n"
                f"• **Feedback Panel:** {submit_fb.mention}\n\n"
                "Next: Use `/product add` to add products and `/product highlight` to post Buy Now cards in category channels!"
            ),
            color=0x10B981,
        )
        apply_brand_footer(summary, cfg)
        await interaction.followup.send(embed=summary, ephemeral=True)

    @app_commands.command(
        name="embed-config",
        description="Customize store branding, colors, footer, and GIF/custom emojis used across embeds.",
    )
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.describe(
        brand_name="Store brand name",
        theme_color_hex="Hex color (e.g. #7C3AED)",
        currency_symbol="Currency symbol (e.g. ৳, $, ₹)",
        footer_text="Global footer text",
        footer_icon="Global footer icon URL",
        emoji_price="Custom/GIF emoji for Price",
        emoji_stock="Custom/GIF emoji for Stock",
        emoji_buy="Custom/GIF emoji for Buy button",
        emoji_star="Custom/GIF emoji for Reviews/Stars",
        emoji_ticket="Custom/GIF emoji for Tickets",
        emoji_staff="Custom/GIF emoji for Staff",
        emoji_category="Custom/GIF emoji for Category",
        emoji_details="Custom/GIF emoji for Product Details",
        payment_methods="Comma-separated payment methods (e.g. bKash, Nagad, Binance)",
    )
    async def embed_config(
        self,
        interaction: discord.Interaction,
        brand_name: Optional[str] = None,
        theme_color_hex: Optional[str] = None,
        currency_symbol: Optional[str] = None,
        footer_text: Optional[str] = None,
        footer_icon: Optional[str] = None,
        emoji_price: Optional[str] = None,
        emoji_stock: Optional[str] = None,
        emoji_buy: Optional[str] = None,
        emoji_star: Optional[str] = None,
        emoji_ticket: Optional[str] = None,
        emoji_staff: Optional[str] = None,
        emoji_category: Optional[str] = None,
        emoji_details: Optional[str] = None,
        payment_methods: Optional[str] = None,
    ):
        updates = {}
        if brand_name is not None:
            updates["brand_name"] = brand_name
        if theme_color_hex is not None:
            try:
                updates["theme_color"] = int(theme_color_hex.strip().lstrip("#"), 16)
            except ValueError:
                return await interaction.response.send_message("❌ Invalid hex color.", ephemeral=True)
        if currency_symbol is not None:
            updates["currency_symbol"] = currency_symbol
        if footer_text is not None:
            updates["footer_text"] = footer_text
        if footer_icon is not None:
            updates["footer_icon"] = footer_icon
        if emoji_price is not None:
            updates["emoji_price"] = emoji_price
        if emoji_stock is not None:
            updates["emoji_stock"] = emoji_stock
        if emoji_buy is not None:
            updates["emoji_buy"] = emoji_buy
        if emoji_star is not None:
            updates["emoji_star"] = emoji_star
        if emoji_ticket is not None:
            updates["emoji_ticket"] = emoji_ticket
        if emoji_staff is not None:
            updates["emoji_staff"] = emoji_staff
        if emoji_category is not None:
            updates["emoji_category"] = emoji_category
        if emoji_details is not None:
            updates["emoji_details"] = emoji_details
        if payment_methods is not None:
            updates["payment_methods"] = payment_methods

        await self.bot.db.update_guild_config(interaction.guild_id, **updates)
        await interaction.response.send_message(
            "✅ Store embed branding & emoji configuration updated!", ephemeral=True
        )

    @app_commands.command(
        name="custom-embed",
        description="Send a high-quality custom embed with GIF emojis, icons, and images to any channel.",
    )
    @app_commands.checks.has_permissions(manage_messages=True)
    async def custom_embed(
        self,
        interaction: discord.Interaction,
        channel: Optional[discord.TextChannel] = None,
    ):
        cfg = await self.bot.db.get_guild_config(interaction.guild_id)
        target = channel or interaction.channel
        await interaction.response.send_modal(CustomEmbedModal(self.bot, target, cfg))


async def setup(bot):
    await bot.add_cog(SetupCog(bot))

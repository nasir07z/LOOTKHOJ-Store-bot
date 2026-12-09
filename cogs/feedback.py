import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional
from utils.embeds import build_feedback_embed


class FeedbackModal(discord.ui.Modal):
    target_name = discord.ui.TextInput(
        label="Target (Product Name / Staff Name / Store)",
        max_length=120,
    )
    rating = discord.ui.TextInput(
        label="Rating (1 to 5)",
        default="5",
        max_length=2,
    )
    comment = discord.ui.TextInput(
        label="Your Review (supports GIF/custom emojis)",
        style=discord.TextStyle.paragraph,
        placeholder="Share your honest experience...",
        max_length=1500,
    )
    custom_emoji = discord.ui.TextInput(
        label="Custom Star/Badge Emoji (optional)",
        required=False,
        placeholder="e.g. <a:star:12345> or ⭐",
        max_length=60,
    )

    def __init__(self, bot, feedback_type: str):
        titles = {
            "product": "Review a Product",
            "staff": "Review a Staff Member",
            "store": "Review Lootkhoj Store",
        }
        super().__init__(title=titles.get(feedback_type, "Submit Feedback"))
        self.bot = bot
        self.feedback_type = feedback_type
        if feedback_type == "store":
            self.target_name.default = "Lootkhoj Store"

    async def on_submit(self, interaction: discord.Interaction):
        try:
            stars = int(self.rating.value.strip())
            if not 1 <= stars <= 5:
                raise ValueError
        except ValueError:
            return await interaction.response.send_message(
                "❌ Rating must be a number between `1` and `5`.", ephemeral=True
            )

        cfg = await self.bot.db.get_guild_config(interaction.guild_id)
        target_str = self.target_name.value.strip()
        comment_str = self.comment.value.strip()
        emoji_str = self.custom_emoji.value.strip()

        await self.bot.db.add_feedback(
            guild_id=interaction.guild_id,
            user_id=interaction.user.id,
            feedback_type=self.feedback_type,
            target_name=target_str,
            rating=stars,
            comment=comment_str,
            custom_emoji=emoji_str or cfg.get("emoji_star", "⭐"),
        )

        embed = build_feedback_embed(
            feedback_type=self.feedback_type,
            target_name=target_str,
            rating=stars,
            comment=comment_str,
            user=interaction.user,
            cfg=cfg,
            custom_emoji=emoji_str,
        )

        ch_key = {
            "product": "product_reviews",
            "staff": "staff_reviews",
            "store": "store_reviews",
        }.get(self.feedback_type, "store_reviews")
        ch_id = cfg["channels"].get(ch_key)
        target_ch = interaction.guild.get_channel(ch_id) if ch_id else interaction.channel

        await target_ch.send(embed=embed)
        await interaction.response.send_message(
            f"✅ Thank you! Your review has been posted in {target_ch.mention}.",
            ephemeral=True,
        )


class FeedbackPanelView(discord.ui.View):
    def __init__(self, bot):
        super().__init__(timeout=None)
        self.bot = bot

    @discord.ui.button(
        label="Review Product",
        style=discord.ButtonStyle.primary,
        emoji="📦",
        custom_id="lk_fb:product",
    )
    async def review_product(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(FeedbackModal(self.bot, "product"))

    @discord.ui.button(
        label="Review Staff",
        style=discord.ButtonStyle.secondary,
        emoji="🛡️",
        custom_id="lk_fb:staff",
    )
    async def review_staff(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(FeedbackModal(self.bot, "staff"))

    @discord.ui.button(
        label="Review Store",
        style=discord.ButtonStyle.success,
        emoji="🏬",
        custom_id="lk_fb:store",
    )
    async def review_store(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(FeedbackModal(self.bot, "store"))


class FeedbackCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="feedback", description="Submit a review for a product, staff member, or the store.")
    @app_commands.choices(
        review_type=[
            app_commands.Choice(name="📦 Review Product", value="product"),
            app_commands.Choice(name="🛡️ Review Staff", value="staff"),
            app_commands.Choice(name="🏬 Review Store", value="store"),
        ]
    )
    async def feedback_cmd(self, interaction: discord.Interaction, review_type: str):
        await interaction.response.send_modal(FeedbackModal(self.bot, review_type))


async def setup(bot):
    await bot.add_cog(FeedbackCog(bot))

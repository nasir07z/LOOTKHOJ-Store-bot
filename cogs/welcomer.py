import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional
from utils.embeds import apply_brand_footer, is_valid_url


class WelcomerCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    welcomer_group = app_commands.Group(name="welcomer", description="Configure customizable Welcomer embeds")

    def _format_text(self, text: str, member: discord.Member) -> str:
        return (
            text.replace("{user}", member.mention)
            .replace("{username}", member.name)
            .replace("{server}", member.guild.name)
            .replace("{member_count}", str(member.guild.member_count))
        )

    def _build_welcome_embed(self, member: discord.Member, wcfg: dict, cfg: dict) -> discord.Embed:
        embed = discord.Embed(
            title=self._format_text(wcfg["title"], member),
            description=self._format_text(wcfg["description"], member),
            color=wcfg.get("embed_color") or cfg["theme_color"],
        )
        if wcfg.get("thumbnail_mode") == "custom" and is_valid_url(wcfg.get("custom_icon")):
            embed.set_thumbnail(url=wcfg["custom_icon"])
        else:
            embed.set_thumbnail(url=member.display_avatar.url)

        if is_valid_url(wcfg.get("banner_url")):
            embed.set_image(url=wcfg["banner_url"])

        return apply_brand_footer(embed, cfg, extra=f"Member #{member.guild.member_count}")

    @welcomer_group.command(name="setup", description="Configure the Welcomer system with custom/GIF emojis & banners.")
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.choices(
        thumbnail_mode=[
            app_commands.Choice(name="User Avatar", value="avatar"),
            app_commands.Choice(name="Custom Icon URL", value="custom"),
        ]
    )
    async def welcomer_setup(
        self,
        interaction: discord.Interaction,
        enabled: bool,
        welcome_channel: Optional[discord.TextChannel] = None,
        goodbye_channel: Optional[discord.TextChannel] = None,
        auto_role: Optional[discord.Role] = None,
        title: Optional[str] = None,
        description: Optional[str] = None,
        banner_url: Optional[str] = None,
        thumbnail_mode: Optional[str] = None,
        custom_icon: Optional[str] = None,
        color_hex: Optional[str] = None,
        dm_welcome: Optional[bool] = None,
    ):
        updates = {"enabled": 1 if enabled else 0}
        if welcome_channel:
            updates["welcome_channel_id"] = welcome_channel.id
        if goodbye_channel:
            updates["goodbye_channel_id"] = goodbye_channel.id
        if auto_role:
            updates["auto_role_id"] = auto_role.id
        if title is not None:
            updates["title"] = title
        if description is not None:
            updates["description"] = description
        if banner_url is not None:
            updates["banner_url"] = banner_url
        if thumbnail_mode is not None:
            updates["thumbnail_mode"] = thumbnail_mode
        if custom_icon is not None:
            updates["custom_icon"] = custom_icon
        if dm_welcome is not None:
            updates["dm_welcome"] = 1 if dm_welcome else 0
        if color_hex is not None:
            try:
                updates["embed_color"] = int(color_hex.strip().lstrip("#"), 16)
            except ValueError:
                return await interaction.response.send_message("❌ Invalid hex color.", ephemeral=True)

        await self.bot.db.update_welcomer(interaction.guild_id, **updates)
        await interaction.response.send_message("✅ Welcomer settings updated!", ephemeral=True)

    @welcomer_group.command(name="test", description="Preview the welcome embed.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def welcomer_test(self, interaction: discord.Interaction):
        wcfg = await self.bot.db.get_welcomer(interaction.guild_id)
        cfg = await self.bot.db.get_guild_config(interaction.guild_id)
        embed = self._build_welcome_embed(interaction.user, wcfg, cfg)
        await interaction.response.send_message(content="👋 **Welcomer Preview:**", embed=embed, ephemeral=True)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        if member.bot:
            return
        wcfg = await self.bot.db.get_welcomer(member.guild.id)
        if not wcfg.get("enabled"):
            return

        cfg = await self.bot.db.get_guild_config(member.guild.id)
        if wcfg.get("auto_role_id"):
            role = member.guild.get_role(wcfg["auto_role_id"])
            if role:
                try:
                    await member.add_roles(role, reason="Lootkhoj Welcomer Auto-Role")
                except Exception:
                    pass

        ch_id = wcfg.get("welcome_channel_id") or cfg["channels"].get("welcome_logs")
        if ch_id:
            ch = member.guild.get_channel(ch_id)
            if ch:
                embed = self._build_welcome_embed(member, wcfg, cfg)
                await ch.send(content=member.mention, embed=embed)

        if wcfg.get("dm_welcome"):
            try:
                embed = self._build_welcome_embed(member, wcfg, cfg)
                await member.send(embed=embed)
            except Exception:
                pass

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        if member.bot:
            return
        wcfg = await self.bot.db.get_welcomer(member.guild.id)
        if not wcfg.get("enabled") or not wcfg.get("goodbye_channel_id"):
            return
        ch = member.guild.get_channel(wcfg["goodbye_channel_id"])
        if ch:
            cfg = await self.bot.db.get_guild_config(member.guild.id)
            embed = discord.Embed(
                title="👋 Member Left",
                description=f"**{member}** has left **{member.guild.name}**. We now have `{member.guild.member_count}` members.",
                color=0xEF4444,
            )
            embed.set_thumbnail(url=member.display_avatar.url)
            apply_brand_footer(embed, cfg)
            await ch.send(embed=embed)


async def setup(bot):
    await bot.add_cog(WelcomerCog(bot))

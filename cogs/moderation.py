import discord
from discord import app_commands
from discord.ext import commands
from datetime import timedelta
from typing import Optional
from utils.embeds import apply_brand_footer


class ModerationCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def _log_mod(self, guild: discord.Guild, title: str, description: str, color: int = 0xF59E0B):
        cfg = await self.bot.db.get_guild_config(guild.id)
        log_id = cfg["channels"].get("mod_logs")
        if log_id:
            ch = guild.get_channel(log_id)
            if ch:
                embed = discord.Embed(title=title, description=description, color=color)
                apply_brand_footer(embed, cfg, extra="Moderation Log")
                await ch.send(embed=embed)

    @app_commands.command(name="ban", description="Ban a member from the server.")
    @app_commands.checks.has_permissions(ban_members=True)
    async def ban(self, interaction: discord.Interaction, member: discord.Member, reason: Optional[str] = "No reason provided"):
        await member.ban(reason=f"{interaction.user}: {reason}")
        await self._log_mod(
            interaction.guild,
            "🔨 Member Banned",
            f"**User:** {member.mention} (`{member.id}`)\n**Moderator:** {interaction.user.mention}\n**Reason:** {reason}",
            color=0xEF4444,
        )
        await interaction.response.send_message(f"🔨 Banned **{member}** (`{reason}`).", ephemeral=True)

    @app_commands.command(name="unban", description="Unban a user by their Discord User ID.")
    @app_commands.checks.has_permissions(ban_members=True)
    async def unban(self, interaction: discord.Interaction, user_id: str, reason: Optional[str] = "Unbanned by staff"):
        try:
            uid = int(user_id.strip())
            user = await self.bot.fetch_user(uid)
            await interaction.guild.unban(user, reason=f"{interaction.user}: {reason}")
        except Exception as e:
            return await interaction.response.send_message(f"❌ Could not unban user: {e}", ephemeral=True)
        await self._log_mod(
            interaction.guild,
            "✅ User Unbanned",
            f"**User:** {user.mention} (`{user.id}`)\n**Moderator:** {interaction.user.mention}\n**Reason:** {reason}",
            color=0x10B981,
        )
        await interaction.response.send_message(f"✅ Unbanned **{user}**.", ephemeral=True)

    @app_commands.command(name="kick", description="Kick a member from the server.")
    @app_commands.checks.has_permissions(kick_members=True)
    async def kick(self, interaction: discord.Interaction, member: discord.Member, reason: Optional[str] = "No reason provided"):
        await member.kick(reason=f"{interaction.user}: {reason}")
        await self._log_mod(
            interaction.guild,
            "👢 Member Kicked",
            f"**User:** {member.mention} (`{member.id}`)\n**Moderator:** {interaction.user.mention}\n**Reason:** {reason}",
        )
        await interaction.response.send_message(f"👢 Kicked **{member}** (`{reason}`).", ephemeral=True)

    @app_commands.command(name="timeout", description="Timeout (mute) a member for a number of minutes.")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def timeout(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        minutes: app_commands.Range[int, 1, 40320],
        reason: Optional[str] = "No reason provided",
    ):
        await member.timeout(timedelta(minutes=minutes), reason=f"{interaction.user}: {reason}")
        await self._log_mod(
            interaction.guild,
            "⏳ Member Timed Out",
            f"**User:** {member.mention}\n**Duration:** `{minutes}m`\n**Moderator:** {interaction.user.mention}\n**Reason:** {reason}",
        )
        await interaction.response.send_message(
            f"⏳ Timed out **{member}** for `{minutes}` minutes.", ephemeral=True
        )

    @app_commands.command(name="untimeout", description="Remove timeout from a member.")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def untimeout(self, interaction: discord.Interaction, member: discord.Member):
        await member.timeout(None, reason=f"Untimeout by {interaction.user}")
        await interaction.response.send_message(f"✅ Removed timeout from **{member}**.", ephemeral=True)

    @app_commands.command(name="warn", description="Warn a member and record it in the database.")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def warn(self, interaction: discord.Interaction, member: discord.Member, reason: str):
        wid = await self.bot.db.add_warning(interaction.guild_id, member.id, interaction.user.id, reason)
        await self._log_mod(
            interaction.guild,
            f"⚠️ Warning #{wid}",
            f"**User:** {member.mention}\n**Moderator:** {interaction.user.mention}\n**Reason:** {reason}",
        )
        await interaction.response.send_message(f"⚠️ Warned **{member}** (Warning `#{wid}`).", ephemeral=True)

    @app_commands.command(name="warnings", description="View warnings for a member.")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def warnings(self, interaction: discord.Interaction, member: discord.Member):
        warns = await self.bot.db.get_warnings(interaction.guild_id, member.id)
        if not warns:
            return await interaction.response.send_message(f"✅ **{member}** has no warnings.", ephemeral=True)
        lines = [f"**#{w['id']}** — {w['reason']} (by <@{w['moderator_id']}>)" for w in warns[:15]]
        embed = discord.Embed(
            title=f"⚠️ Warnings for {member}",
            description="\n".join(lines),
            color=0xF59E0B,
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="clear", description="Delete a number of messages from the current channel.")
    @app_commands.checks.has_permissions(manage_messages=True)
    async def clear(self, interaction: discord.Interaction, amount: app_commands.Range[int, 1, 100]):
        await interaction.response.defer(ephemeral=True)
        deleted = await interaction.channel.purge(limit=amount)
        await interaction.followup.send(f"🧹 Deleted `{len(deleted)}` messages.", ephemeral=True)

    @app_commands.command(name="lock", description="Lock the current channel for @everyone.")
    @app_commands.checks.has_permissions(manage_channels=True)
    async def lock(self, interaction: discord.Interaction):
        await interaction.channel.set_permissions(interaction.guild.default_role, send_messages=False)
        await interaction.response.send_message("🔒 Channel locked.")

    @app_commands.command(name="unlock", description="Unlock the current channel for @everyone.")
    @app_commands.checks.has_permissions(manage_channels=True)
    async def unlock(self, interaction: discord.Interaction):
        await interaction.channel.set_permissions(interaction.guild.default_role, send_messages=True)
        await interaction.response.send_message("🔓 Channel unlocked.")

    @app_commands.command(name="slowmode", description="Set slowmode delay (in seconds) for the current channel.")
    @app_commands.checks.has_permissions(manage_channels=True)
    async def slowmode(self, interaction: discord.Interaction, seconds: app_commands.Range[int, 0, 21600]):
        await interaction.channel.edit(slowmode_delay=seconds)
        await interaction.response.send_message(f"🐢 Slowmode set to `{seconds}s`.")


async def setup(bot):
    await bot.add_cog(ModerationCog(bot))

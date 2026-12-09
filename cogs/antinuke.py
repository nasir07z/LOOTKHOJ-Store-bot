import time
from collections import defaultdict
import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional
from utils.embeds import apply_brand_footer


class AntiNukeCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        # {(guild_id, user_id): [timestamps]}
        self.action_tracker: dict[tuple[int, int], list[float]] = defaultdict(list)

    antinuke_group = app_commands.Group(name="antinuke", description="Anti-Nuke protection & whitelist settings")

    async def _log_antinuke(self, guild: discord.Guild, title: str, description: str, color: int = 0xEF4444):
        ancfg = await self.bot.db.get_antinuke(guild.id)
        cfg = await self.bot.db.get_guild_config(guild.id)
        ch_id = ancfg.get("log_channel_id") or cfg["channels"].get("antinuke_logs")
        if ch_id:
            ch = guild.get_channel(ch_id)
            if ch:
                embed = discord.Embed(title=title, description=description, color=color)
                apply_brand_footer(embed, cfg, extra="Anti-Nuke Shield")
                await ch.send(embed=embed)

    async def _handle_suspicious_action(self, guild: discord.Guild, action_type: discord.AuditLogAction, label: str):
        ancfg = await self.bot.db.get_antinuke(guild.id)
        if not ancfg.get("enabled"):
            return

        executor = None
        try:
            async for entry in guild.audit_logs(limit=1, action=action_type):
                executor = entry.user
                break
        except discord.Forbidden:
            return

        if not executor or executor.id == self.bot.user.id or executor.id == guild.owner_id:
            return
        if await self.bot.db.is_whitelisted(guild.id, executor.id):
            return

        now = time.time()
        window = int(ancfg.get("window_seconds", 10))
        threshold = int(ancfg.get("threshold", 3))
        key = (guild.id, executor.id)
        self.action_tracker[key] = [t for t in self.action_tracker[key] if now - t <= window]
        self.action_tracker[key].append(now)

        if len(self.action_tracker[key]) >= threshold:
            self.action_tracker[key].clear()
            punishment = ancfg.get("punishment", "strip_roles")
            member = guild.get_member(executor.id)
            outcome = "Action attempted"
            try:
                if punishment == "ban":
                    await guild.ban(executor, reason=f"Anti-Nuke triggered: {label}")
                    outcome = "🔨 Banned"
                elif punishment == "kick" and member:
                    await member.kick(reason=f"Anti-Nuke triggered: {label}")
                    outcome = "👢 Kicked"
                elif member:
                    roles_to_remove = [r for r in member.roles if r != guild.default_role and r < guild.me.top_role]
                    await member.remove_roles(*roles_to_remove, reason=f"Anti-Nuke triggered: {label}")
                    outcome = "🛡️ Stripped all roles"
            except Exception as e:
                outcome = f"⚠️ Failed to punish ({e})"

            await self._log_antinuke(
                guild,
                "🚨 Anti-Nuke Triggered!",
                f"**Executor:** {executor.mention} (`{executor.id}`)\n"
                f"**Trigger:** {label} (`{threshold}` actions in `{window}s`)\n"
                f"**Punishment:** {outcome}",
            )

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel):
        await self._handle_suspicious_action(channel.guild, discord.AuditLogAction.channel_delete, "Mass Channel Delete")

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role):
        await self._handle_suspicious_action(role.guild, discord.AuditLogAction.role_delete, "Mass Role Delete")

    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user: discord.User):
        await self._handle_suspicious_action(guild, discord.AuditLogAction.ban, "Mass Member Ban")

    @commands.Cog.listener()
    async def on_webhooks_update(self, channel: discord.abc.GuildChannel):
        await self._handle_suspicious_action(channel.guild, discord.AuditLogAction.webhook_create, "Webhook Spam/Creation")

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        if not member.bot:
            return
        ancfg = await self.bot.db.get_antinuke(member.guild.id)
        if not ancfg.get("enabled") or not ancfg.get("anti_bot"):
            return
        try:
            async for entry in member.guild.audit_logs(limit=1, action=discord.AuditLogAction.bot_add):
                if entry.target.id == member.id:
                    adder = entry.user
                    if adder.id != member.guild.owner_id and not await self.bot.db.is_whitelisted(member.guild.id, adder.id):
                        await member.kick(reason="Anti-Nuke: Unauthorized Bot Add")
                        await self._log_antinuke(
                            member.guild,
                            "🤖 Unauthorized Bot Blocked",
                            f"Kicked bot {member.mention} added by unwhitelisted user {adder.mention}.",
                        )
                    break
        except Exception:
            pass

    @antinuke_group.command(name="config", description="Configure Anti-Nuke protection.")
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.choices(
        punishment=[
            app_commands.Choice(name="Strip Roles (Quarantine)", value="strip_roles"),
            app_commands.Choice(name="Kick", value="kick"),
            app_commands.Choice(name="Ban", value="ban"),
        ]
    )
    async def antinuke_config(
        self,
        interaction: discord.Interaction,
        enabled: bool,
        punishment: Optional[str] = None,
        threshold: Optional[app_commands.Range[int, 1, 20]] = None,
        window_seconds: Optional[app_commands.Range[int, 3, 60]] = None,
        anti_bot: Optional[bool] = None,
    ):
        if interaction.user.id != interaction.guild.owner_id and not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message("❌ Admin required.", ephemeral=True)

        updates = {"enabled": 1 if enabled else 0}
        if punishment:
            updates["punishment"] = punishment
        if threshold is not None:
            updates["threshold"] = threshold
        if window_seconds is not None:
            updates["window_seconds"] = window_seconds
        if anti_bot is not None:
            updates["anti_bot"] = 1 if anti_bot else 0

        await self.bot.db.update_antinuke(interaction.guild_id, **updates)
        await interaction.response.send_message("🛡️ Anti-Nuke configuration updated!", ephemeral=True)

    @antinuke_group.command(name="whitelist", description="Add or remove a trusted user from Anti-Nuke.")
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.choices(
        action=[
            app_commands.Choice(name="Add", value="add"),
            app_commands.Choice(name="Remove", value="remove"),
        ]
    )
    async def antinuke_whitelist(
        self, interaction: discord.Interaction, action: str, user: discord.Member
    ):
        if action == "add":
            await self.bot.db.add_whitelist(interaction.guild_id, user.id)
            await interaction.response.send_message(f"✅ Added {user.mention} to Anti-Nuke whitelist.", ephemeral=True)
        else:
            await self.bot.db.remove_whitelist(interaction.guild_id, user.id)
            await interaction.response.send_message(f"🗑️ Removed {user.mention} from Anti-Nuke whitelist.", ephemeral=True)


async def setup(bot):
    await bot.add_cog(AntiNukeCog(bot))

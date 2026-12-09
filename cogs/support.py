import time
import discord
from discord.ext import commands
from utils.embeds import apply_brand_footer
from utils.transcripts import generate_transcript_file

SUPPORT_PING_COOLDOWNS: dict[int, float] = {}
PING_COOLDOWN_SECONDS = 300


class SupportModal(discord.ui.Modal):
    subject = discord.ui.TextInput(
        label="Subject / Topic",
        placeholder="e.g. Payment issue, Product delivery question...",
        max_length=120,
    )
    details = discord.ui.TextInput(
        label="Describe your issue",
        style=discord.TextStyle.paragraph,
        placeholder="Explain clearly so our staff can help you fast...",
        max_length=1500,
    )

    def __init__(self, bot, ticket_type: str):
        title = "Open Customer Support Ticket" if ticket_type == "customer" else "Request Voice (VC) Support"
        super().__init__(title=title)
        self.bot = bot
        self.ticket_type = ticket_type

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        cfg = await self.bot.db.get_guild_config(guild.id)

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

        prefix = "support" if self.ticket_type == "customer" else "vc-support"
        safe_name = "".join(c for c in interaction.user.name.lower() if c.isalnum())[:12] or "user"
        ch = await guild.create_text_channel(
            name=f"{prefix}-{safe_name}",
            category=category,
            overwrites=overwrites,
            reason=f"{self.ticket_type} support ticket by {interaction.user}",
        )

        tid = await self.bot.db.create_ticket(
            guild_id=guild.id,
            user_id=interaction.user.id,
            channel_id=ch.id,
            ticket_type=self.ticket_type,
            subject=self.subject.value.strip(),
            description=self.details.value.strip(),
        )

        vc_info = ""
        if self.ticket_type == "vc":
            vc_id = cfg["channels"].get("vc_support_waiting")
            vc_mention = f"<#{vc_id}>" if vc_id else "**VC Support Waiting**"
            vc_info = f"\n\n🎙️ **Voice Support:** Please join {vc_mention} — a staff member will join or move you shortly!"

        embed = discord.Embed(
            title=f"{cfg.get('emoji_ticket', '🎫')} {'Customer Support' if self.ticket_type == 'customer' else 'VC Support'} Ticket #{tid}",
            description=(
                f"**Subject:** {self.subject.value.strip()}\n"
                f"**Details:**\n> {self.details.value.strip()}"
                f"{vc_info}"
            ),
            color=cfg["theme_color"],
        )
        embed.add_field(name="👤 Opened By", value=interaction.user.mention, inline=True)
        embed.add_field(name="📌 Type", value=f"`{self.ticket_type.upper()}`", inline=True)
        embed.set_thumbnail(url=interaction.user.display_avatar.url)
        apply_brand_footer(embed, cfg, extra=f"Ticket #{tid}")

        staff_ping = staff_role.mention if staff_role else "@Staff"
        await ch.send(
            content=f"{interaction.user.mention} | {staff_ping}",
            embed=embed,
            view=SupportTicketView(self.bot),
        )
        await interaction.followup.send(
            f"✅ Ticket **#{tid}** opened at {ch.mention}!", ephemeral=True
        )


class SupportPanelView(discord.ui.View):
    def __init__(self, bot):
        super().__init__(timeout=None)
        self.bot = bot

    @discord.ui.button(
        label="Customer Support",
        style=discord.ButtonStyle.primary,
        emoji="🎧",
        custom_id="lk_support_panel:customer",
    )
    async def open_customer_support(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(SupportModal(self.bot, "customer"))

    @discord.ui.button(
        label="VC Support",
        style=discord.ButtonStyle.success,
        emoji="🎙️",
        custom_id="lk_support_panel:vc",
    )
    async def open_vc_support(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(SupportModal(self.bot, "vc"))


class SupportTicketView(discord.ui.View):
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
        custom_id="lk_ticket:ping_staff",
    )
    async def ping_staff(self, interaction: discord.Interaction, button: discord.ui.Button):
        now = time.time()
        last = SUPPORT_PING_COOLDOWNS.get(interaction.channel_id, 0)
        if now - last < PING_COOLDOWN_SECONDS:
            rem = int(PING_COOLDOWN_SECONDS - (now - last))
            return await interaction.response.send_message(
                f"⏳ Please wait `{rem}s` before pinging staff again.", ephemeral=True
            )
        SUPPORT_PING_COOLDOWNS[interaction.channel_id] = now
        cfg = await self.bot.db.get_guild_config(interaction.guild_id)
        staff_role = interaction.guild.get_role(cfg["staff_role_id"]) if cfg.get("staff_role_id") else None
        mention = staff_role.mention if staff_role else "@here"
        await interaction.response.send_message(
            f"🔔 {mention} — {interaction.user.mention} needs assistance in this ticket!"
        )

    @discord.ui.button(
        label="Claim Ticket",
        style=discord.ButtonStyle.primary,
        emoji="✋",
        custom_id="lk_ticket:claim",
    )
    async def claim_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        cfg = await self.bot.db.get_guild_config(interaction.guild_id)
        if not self._is_staff(interaction, cfg):
            return await interaction.response.send_message(
                "❌ Only staff can claim tickets.", ephemeral=True
            )
        ticket = await self.bot.db.get_ticket_by_channel(interaction.channel_id)
        if ticket:
            await self.bot.db.update_ticket(ticket["id"], claimed_by=interaction.user.id)
        await interaction.response.send_message(
            f"✋ {interaction.user.mention} has claimed this ticket!"
        )

    @discord.ui.button(
        label="Close Ticket",
        style=discord.ButtonStyle.danger,
        emoji="🔒",
        custom_id="lk_ticket:close",
    )
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        cfg = await self.bot.db.get_guild_config(interaction.guild_id)
        ticket = await self.bot.db.get_ticket_by_channel(interaction.channel_id)
        if not self._is_staff(interaction, cfg) and (not ticket or ticket["user_id"] != interaction.user.id):
            return await interaction.response.send_message("❌ Permission denied.", ephemeral=True)

        await interaction.response.send_message("🔒 Saving transcript & closing ticket...")
        if ticket:
            await self.bot.db.update_ticket(ticket["id"], status="closed")
        transcript = await generate_transcript_file(
            interaction.channel, f"Support Ticket #{ticket['id'] if ticket else 'Unknown'}"
        )
        log_id = cfg["channels"].get("ticket_logs")
        if log_id:
            log_ch = interaction.guild.get_channel(log_id)
            if log_ch:
                await log_ch.send(
                    content=f"🎫 Transcript for {interaction.channel.name} (Closed by {interaction.user.mention})",
                    file=transcript,
                )
        await interaction.channel.delete(reason=f"Ticket closed by {interaction.user}")


class SupportCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_voice_state_update(
        self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState
    ):
        if member.bot or not after.channel or before.channel == after.channel:
            return
        cfg = await self.bot.db.get_guild_config(member.guild.id)
        vc_wait_id = cfg["channels"].get("vc_support_waiting")
        if not vc_wait_id or after.channel.id != vc_wait_id:
            return

        log_id = cfg["channels"].get("ticket_logs")
        if log_id:
            log_ch = member.guild.get_channel(log_id)
            if log_ch:
                staff_role = member.guild.get_role(cfg["staff_role_id"]) if cfg.get("staff_role_id") else None
                ping = staff_role.mention if staff_role else "@Staff"
                await log_ch.send(
                    f"🎙️ {ping} — {member.mention} joined {after.channel.mention} for **VC Support**!"
                )


async def setup(bot):
    await bot.add_cog(SupportCog(bot))

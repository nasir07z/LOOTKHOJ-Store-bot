import io
import discord
from datetime import datetime, timezone


async def generate_transcript_file(channel: discord.TextChannel, title: str) -> discord.File:
    lines = [
        f"==========================================",
        f"Lootkhoj Store — Ticket Transcript",
        f"Title: {title}",
        f"Channel: #{channel.name} ({channel.id})",
        f"Exported: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}",
        f"==========================================\n",
    ]
    messages = []
    async for msg in channel.history(limit=500, oldest_first=True):
        ts = msg.created_at.strftime("%Y-%m-%d %H:%M:%S")
        author = f"{msg.author} ({msg.author.id})"
        content = msg.content or ""
        if msg.embeds and not content:
            content = f"[Embed: {msg.embeds[0].title or 'Untitled'}]"
        if msg.attachments:
            att_urls = ", ".join(a.url for a in msg.attachments)
            content = f"{content} [Attachments: {att_urls}]".strip()
        messages.append(f"[{ts}] {author}: {content}")

    lines.extend(messages)
    buf = io.BytesIO("\n".join(lines).encode("utf-8"))
    return discord.File(fp=buf, filename=f"transcript-{channel.name}.txt")

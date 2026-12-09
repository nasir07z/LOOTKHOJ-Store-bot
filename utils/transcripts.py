import io
import html
import discord
from datetime import datetime, timezone
from typing import Optional


async def generate_html_transcript_bytes(
    channel: discord.TextChannel,
    title: str,
    subtitle: str = "Lootkhoj Store • Official Deal Record",
) -> bytes:
    rows = []
    msg_count = 0
    async for msg in channel.history(limit=500, oldest_first=True):
        msg_count += 1
        ts = msg.created_at.strftime("%Y-%m-%d %H:%M UTC")
        avatar = html.escape(str(msg.author.display_avatar.url))
        author_name = html.escape(msg.author.display_name)
        author_tag = html.escape(f"{msg.author} ({msg.author.id})")
        bot_badge = '<span class="badge">BOT</span>' if msg.author.bot else ""
        content_html = html.escape(msg.content or "").replace("\n", "<br>")

        embeds_html = ""
        for emb in msg.embeds:
            emb_title = html.escape(emb.title or "")
            emb_desc = html.escape(emb.description or "").replace("\n", "<br>")
            fields_html = "".join(
                f'<div class="emb-field"><div class="emb-fn">{html.escape(f.name)}</div><div class="emb-fv">{html.escape(f.value).replace(chr(10), "<br>")}</div></div>'
                for f in emb.fields
            )
            embeds_html += (
                f'<div class="embed">'
                f'{f"<div class=emb-title>{emb_title}</div>" if emb_title else ""}'
                f'{f"<div class=emb-desc>{emb_desc}</div>" if emb_desc else ""}'
                f'{fields_html}'
                f'</div>'
            )

        atts_html = ""
        if msg.attachments:
            links = " ".join(
                f'<a class="att" href="{html.escape(a.url)}" target="_blank">📎 {html.escape(a.filename)}</a>'
                for a in msg.attachments
            )
            atts_html = f'<div class="atts">{links}</div>'

        rows.append(
            f'<div class="msg">'
            f'<img class="av" src="{avatar}" alt="avatar"/>'
            f'<div class="body">'
            f'<div class="meta"><span class="name" title="{author_tag}">{author_name}</span>{bot_badge}<span class="ts">{ts}</span></div>'
            f'{f"<div class=content>{content_html}</div>" if content_html else ""}'
            f'{embeds_html}{atts_html}'
            f'</div></div>'
        )

    exported = datetime.now(timezone.utc).strftime("%B %d, %Y at %H:%M UTC")
    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>{html.escape(title)} — Transcript</title>
<style>
  body{{margin:0;background:#0f1117;color:#e5e7eb;font-family:Inter,system-ui,-apple-system,sans-serif;line-height:1.5}}
  .wrap{{max-width:860px;margin:28px auto;padding:0 16px}}
  .header{{background:linear-gradient(135deg,#181b24,#1f1b2e);border:1px solid #2b2f3d;border-radius:14px;padding:20px 24px;margin-bottom:18px}}
  .sub{{color:#a78bfa;font-size:12px;font-weight:700;letter-spacing:.08em;text-transform:uppercase}}
  h1{{margin:6px 0 4px;font-size:20px;color:#fff}}
  .info{{font-size:13px;color:#9ca3af}}
  .msg{{display:flex;gap:14px;padding:12px 14px;border-radius:10px;background:#161922;border:1px solid #222634;margin-bottom:10px}}
  .av{{width:40px;height:40px;border-radius:50%;object-fit:cover;flex-shrink:0}}
  .body{{flex:1;min-width:0}}
  .meta{{display:flex;align-items:center;gap:8px;margin-bottom:4px}}
  .name{{font-weight:600;color:#fff;font-size:14px}}
  .badge{{background:#5865f2;color:#fff;font-size:10px;font-weight:700;padding:1px 5px;border-radius:4px}}
  .ts{{font-size:11px;color:#6b7280}}
  .content{{font-size:14px;color:#d1d5db;word-wrap:break-word}}
  .embed{{margin-top:8px;background:#1e2230;border-left:4px solid #7c3aed;border-radius:6px;padding:10px 12px}}
  .emb-title{{font-weight:700;color:#fff;font-size:14px;margin-bottom:4px}}
  .emb-desc{{font-size:13px;color:#cbd5e1;margin-bottom:6px}}
  .emb-field{{margin-top:6px}}
  .emb-fn{{font-size:12px;font-weight:700;color:#e2e8f0}}
  .emb-fv{{font-size:13px;color:#94a3b8}}
  .atts{{margin-top:8px;display:flex;flex-wrap:wrap;gap:8px}}
  .att{{font-size:12px;color:#93c5fd;text-decoration:none;background:#1e293b;padding:4px 8px;border-radius:6px}}
</style>
</head>
<body>
<div class="wrap">
  <div class="header">
    <div class="sub">{html.escape(subtitle)}</div>
    <h1>{html.escape(title)}</h1>
    <div class="info">Channel: #{html.escape(channel.name)} • Messages: {msg_count} • Exported: {exported}</div>
  </div>
  {"".join(rows) if rows else "<p style='color:#9ca3af'>No messages recorded.</p>"}
</div>
</body>
</html>"""
    return doc.encode("utf-8")


async def generate_transcript_file(channel: discord.TextChannel, title: str) -> discord.File:
    raw = await generate_html_transcript_bytes(channel, title)
    return discord.File(fp=io.BytesIO(raw), filename=f"transcript-{channel.name}.html")

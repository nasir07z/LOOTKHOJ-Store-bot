# Lootkhoj Discord Store Bot (GitHub + Supabase + Railway Ready)

A complete, modular Discord Store, Order, Support, Feedback, Welcomer, Anti-Nuke, and Moderation bot built with `discord.py` 2.x and **Supabase PostgreSQL (`asyncpg`)**, ready for 24/7 hosting on **Railway**.

## Deployment Guide: GitHub → Supabase → Railway

### 1. Supabase Setup (Database)
1. Create a new project on [Supabase](https://supabase.com).
2. Go to **Project Settings → Database → Connection String (URI)**.
3. Copy the **Transaction Pooler** URI (port `6543`) and replace `[YOUR-PASSWORD]` with your database password:
   ```
   postgresql://postgres.YOUR_PROJECT_REF:YOUR_PASSWORD@aws-0-ap-southeast-1.pooler.supabase.com:6543/postgres
   ```
   *(The bot automatically creates all tables on startup, or you can run `supabase_schema.sql` in the Supabase SQL Editor.)*

### 2. Discord Bot Setup
1. Go to the [Discord Developer Portal](https://discord.com/developers/applications) and create/select your application.
2. Under **Bot**, copy your **Bot Token** and enable all 3 Privileged Gateway Intents:
   - **Presence Intent**
   - **Server Members Intent**
   - **Message Content Intent**
3. Under **OAuth2 → URL Generator**, select `bot` and `applications.commands` with **Administrator** permission and invite the bot to your server.

### 3. GitHub Setup
1. Create a new GitHub repository (private or public).
2. Extract this zip and push the files to your repo:
   ```bash
   git init
   git add .
   git commit -m "Initial Lootkhoj Discord Bot"
   git branch -M main
   git remote add origin https://github.com/YOUR_USERNAME/lootkhoj-bot.git
   git push -u origin main
   ```
   *(`.gitignore` already excludes `.env` so your secrets are never pushed.)*

### 4. Railway Hosting (24/7)
1. Go to [Railway](https://railway.app) → **New Project → Deploy from GitHub repo** and select your repo.
2. Go to **Variables** and add:
   - `DISCORD_TOKEN` = your Discord bot token
   - `DATABASE_URL` = your Supabase Postgres URI
3. Railway automatically detects `Procfile` (`worker: python bot.py`) and `railway.toml` and starts the bot!
4. Once online, run `/setup-store` in your Discord server as an Administrator.

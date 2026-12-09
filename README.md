# Lootkhoj Discord Store Bot

Starter implementation turning the supplied Glassy Pro UI concept into a real Discord bot backed by Supabase.

## Included
- TypeScript + Discord.js v14 bot
- Slash commands: `/setup-store`, `/store`, `/buy`, `/my-orders`, `/order-status`, `/staff-order`, `/ticket`
- Supabase schema for products, orders, order event audit, tickets, reviews, settings
- Atomic stock reservation in PostgreSQL RPC (finite stock cannot be oversold by concurrent checkout)
- Private staff/customer support ticket channels
- Railway-ready environment configuration and GitHub workflow foundation

## Deploy
1. Create a Supabase project; open SQL Editor and run `supabase/schema.sql`.
2. Add products in Supabase `products` table. `stock = NULL` means unlimited.
3. Create Discord application/bot, enable Server Members intent only if you later add member events, invite with `applications.commands`, `bot`, and Manage Channels/Send Messages/Embed Links permissions.
4. Copy `.env.example` to `.env` and populate secrets.
5. `npm install`; `npm run deploy:commands`; `npm run dev`.
6. Push to GitHub and deploy the repo to Railway. Set the same environment variables in Railway. Build command: `npm run build`; start command: `npm start`.

## Important production hardening before public launch
- Never commit `.env` or expose Supabase service-role key. Rotate it immediately if leaked.
- Restrict Railway secrets and GitHub access.
- Add Supabase RLS policies for any direct client access; this bot uses service role only server-side.
- Add payment webhook verification for any automatic gateway. bKash/Nagad instructions here are manual-payment flow, not a verified API integration.
- Implement payment proof review, refund workflow, delivery vault/encrypted fulfillment, role/permission audit, ticket close/transcript retention, moderation action confirmation and rate limits.
- `/setup-store` only creates/checks Discord category/channel structure; Discord API cannot create a complete shop/payment system from a visual mockup alone.
- Anti-nuke protections are not included as an enforcement module in this starter. Use Discord audit logs, strict bot permissions, trusted-role allowlists, action thresholds, and tested rollback/punishment safeguards before enabling.
- Test in a private development guild and use legitimate, authorized products/services only.

## Note
This is a functional starter core, not a claim that every UI prototype feature (embed studio live editor, reviews moderation, auto-role/welcome, voice waiting room, anti-nuke, automated gateway checkout, delivery automation) is already implemented. Those are next modules to add with proper permissions and tests.

import asyncio
import logging
import discord
from discord.ext import commands
from config import DISCORD_TOKEN, DEFAULT_PREFIX
from database import Database

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger("LootkhojBot")

EXTENSIONS = [
    "cogs.setup",
    "cogs.products",
    "cogs.orders",
    "cogs.support",
    "cogs.feedback",
    "cogs.welcomer",
    "cogs.antinuke",
    "cogs.moderation",
]


class LootkhojBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.all()
        super().__init__(
            command_prefix=DEFAULT_PREFIX,
            intents=intents,
            help_command=None,
        )
        self.db = Database()

    async def setup_hook(self):
        await self.db.connect()
        logger.info("Connected to SQLite database.")

        for ext in EXTENSIONS:
            try:
                await self.load_extension(ext)
                logger.info(f"Loaded extension: {ext}")
            except Exception as e:
                logger.exception(f"Failed to load {ext}: {e}")

        # Register persistent views so buttons work after restarts
        from cogs.orders import OrderPanelView, OrderTicketView
        from cogs.support import SupportPanelView, SupportTicketView
        from cogs.feedback import FeedbackPanelView

        self.add_view(OrderPanelView(self))
        self.add_view(OrderTicketView(self))
        self.add_view(SupportPanelView(self))
        self.add_view(SupportTicketView(self))
        self.add_view(FeedbackPanelView(self))

        await self.tree.sync()
        logger.info("Slash commands synced globally.")

    async def close(self):
        await self.db.close()
        await super().close()

    async def on_ready(self):
        logger.info(f"Logged in as {self.user} (ID: {self.user.id})")
        await self.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.watching,
                name="Lootkhoj Store 🛒 | /setup-store",
            )
        )


async def main():
    if not DISCORD_TOKEN:
        raise RuntimeError("DISCORD_TOKEN is missing! Set it in .env")
    bot = LootkhojBot()
    async with bot:
        await bot.start(DISCORD_TOKEN)


if __name__ == "__main__":
    asyncio.run(main())

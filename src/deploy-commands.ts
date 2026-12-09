import { REST, Routes } from 'discord.js';
import { env } from './env.js';
import { commands } from './commands.js';
const rest = new REST({ version: '10' }).setToken(env.DISCORD_TOKEN);
await rest.put(env.DISCORD_GUILD_ID
  ? Routes.applicationGuildCommands(env.DISCORD_CLIENT_ID, env.DISCORD_GUILD_ID)
  : Routes.applicationCommands(env.DISCORD_CLIENT_ID), { body: commands });
console.log(`Registered ${commands.length} slash commands.`);

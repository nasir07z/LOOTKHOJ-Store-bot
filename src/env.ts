import 'dotenv/config';
import { z } from 'zod';
const schema = z.object({
  DISCORD_TOKEN: z.string().min(1), DISCORD_CLIENT_ID: z.string().min(1),
  DISCORD_GUILD_ID: z.string().optional(), SUPABASE_URL: z.string().url(),
  SUPABASE_SERVICE_ROLE_KEY: z.string().min(1), STORE_NAME: z.string().default('Lootkhoj Store'),
  STAFF_ROLE_ID: z.string().optional(), LOG_CHANNEL_ID: z.string().optional(),
  PAYMENT_INSTRUCTIONS_BKASH: z.string().default('Contact staff for payment instructions.'),
  PAYMENT_INSTRUCTIONS_NAGAD: z.string().default('Contact staff for payment instructions.')
});
export const env = schema.parse(process.env);

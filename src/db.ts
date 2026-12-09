import { createClient } from '@supabase/supabase-js';
import { env } from './env.js';
// Service role is server-only. Never expose it in a website/client bundle.
export const db = createClient(env.SUPABASE_URL, env.SUPABASE_SERVICE_ROLE_KEY, {
  auth: { persistSession: false, autoRefreshToken: false }
});

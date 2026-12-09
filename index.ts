import {
  Client,
  GatewayIntentBits,
  Events,
  EmbedBuilder,
  ChannelType,
  PermissionFlagsBits
} from 'discord.js';

import { env } from './env.js';
import { db } from './db.js';

// ==========================================
// LOOTKHOJ DISCORD STORE BOT
// ==========================================

const client = new Client({
  intents: [GatewayIntentBits.Guilds]
});

// ==========================================
// HELPERS
// ==========================================

const money = (n: number) =>
  `৳${Number(n).toLocaleString('en-BD')}`;

const isStaff = (interaction: any) =>
  !!env.STAFF_ROLE_ID &&
  interaction.member?.roles?.cache?.has(env.STAFF_ROLE_ID);

const embed = (
  title: string,
  description: string,
  color = 0x8b5cf6
) =>
  new EmbedBuilder()
    .setTitle(title)
    .setDescription(description)
    .setColor(color)
    .setFooter({
      text: `${env.STORE_NAME} • Lootkhoj`
    })
    .setTimestamp();

// ==========================================
// CHANNEL MANAGEMENT
// ==========================================

async function ensureCategory(guild: any, name: string) {
  let category = guild.channels.cache.find(
    (channel: any) =>
      channel.type === ChannelType.GuildCategory &&
      channel.name === name
  );

  if (!category) {
    category = await guild.channels.create({
      name,
      type: ChannelType.GuildCategory
    });
  }

  return category;
}

async function ensureText(
  guild: any,
  category: any,
  name: string,
  staffOnly = false
) {
  let channel = guild.channels.cache.find(
    (ch: any) =>
      ch.type === ChannelType.GuildText &&
      ch.name === name
  );

  if (!channel) {
    channel = await guild.channels.create({
      name,
      type: ChannelType.GuildText,
      parent: category.id,

      permissionOverwrites: staffOnly
        ? [
            {
              id: guild.roles.everyone.id,
              deny: [PermissionFlagsBits.ViewChannel]
            },

            ...(env.STAFF_ROLE_ID
              ? [
                  {
                    id: env.STAFF_ROLE_ID,
                    allow: [
                      PermissionFlagsBits.ViewChannel,
                      PermissionFlagsBits.SendMessages
                    ]
                  }
                ]
              : [])
          ]
        : undefined
    });
  }

  return channel;
}

// ==========================================
// BOT READY
// ==========================================

client.once(Events.ClientReady, (readyClient) => {
  console.log('================================');
  console.log('       LOOTKHOJ BOT ONLINE       ');
  console.log('================================');
  console.log(`Bot: ${readyClient.user.tag}`);
  console.log(`Guild ID: ${env.DISCORD_GUILD_ID || 'Global'}`);
  console.log('Status: Online');
  console.log('================================');
});

// ==========================================
// INTERACTION HANDLER
// ==========================================

client.on(Events.InteractionCreate, async (interaction) => {
  if (!interaction.isChatInputCommand()) return;

  try {
    const cmd = interaction.commandName;

    // ======================================
    // SETUP STORE
    // ======================================

    if (cmd === 'setup-store') {
      if (!isStaff(interaction)) {
        return interaction.reply({
          content: 'You need staff permission to use this command.',
          ephemeral: true
        });
      }

      const guild = interaction.guild!;

      const store = await ensureCategory(
        guild,
        '🏪 LOOTKHOJ STORE'
      );

      const support = await ensureCategory(
        guild,
        '🎫 SUPPORT & ORDERS'
      );

      const reviews = await ensureCategory(
        guild,
        '⭐ FEEDBACK & REVIEWS'
      );

      const staff = await ensureCategory(
        guild,
        '🔐 STAFF & LOGS'
      );

      for (const name of [
        'gaming-currency',
        'gaming-subscription',
        'digital-products',
        'digital-subscription',
        'ott-subscription',
        'discord-items',
        'others'
      ]) {
        await ensureText(guild, store, name);
      }

      for (const name of [
        'order-panel',
        'customer-support',
        'order-logs',
        'ticket-logs'
      ]) {
        await ensureText(
          guild,
          support,
          name,
          name.endsWith('logs')
        );
      }

      for (const name of [
        'submit-feedback',
        'product-reviews',
        'staff-reviews',
        'store-reviews'
      ]) {
        await ensureText(guild, reviews, name);
      }

      for (const name of [
        'embed-studio',
        'welcomer-setup',
        'antinuke-shield',
        'moderation-logs'
      ]) {
        await ensureText(guild, staff, name, true);
      }

      return interaction.reply({
        embeds: [
          embed(
            'Store Structure Created!',
            'Lootkhoj store categories and channels have been created successfully.\n\nConfigure your staff permissions and store panels before opening the store.',
            0x10b981
          )
        ],
        ephemeral: true
      });
    }

    // ======================================
    // STORE
    // ======================================

    if (cmd === 'store') {
      const { data, error } = await db
        .from('products')
        .select('id,name,description,price_bdt,stock,category')
        .eq('active', true)
        .order('category');

      if (error) throw error;

      const lines = (data || [])
        .map(
          (product) =>
            `**#${product.id} · ${product.name}** — ${money(product.price_bdt)}\n` +
            `${product.description || ''}\n` +
            `Stock: ${
              product.stock === null
                ? 'Unlimited'
                : product.stock
            }`
        )
        .join('\n\n');

      return interaction.reply({
        embeds: [
          embed(
            `${env.STORE_NAME} — Catalog`,
            lines || 'No active products available right now.'
          )
        ],
        ephemeral: true
      });
    }

    // ======================================
    // BUY
    // ======================================

    if (cmd === 'buy') {
      const productId = interaction.options.getInteger(
        'product_id',
        true
      );

      const quantity = interaction.options.getInteger(
        'quantity',
        true
      );

      const method = interaction.options.getString(
        'payment',
        true
      );

      const note = interaction.options.getString(
        'delivery_note',
        true
      );

      // Atomic stock reservation through Supabase RPC.
      const { data, error } = await db.rpc(
        'create_store_order',
        {
          p_product_id: productId,
          p_user_id: interaction.user.id,
          p_quantity: quantity,
          p_payment_method: method,
          p_delivery_note: note
        }
      );

      if (error) throw error;

      const order = Array.isArray(data) ? data[0] : data;

      if (!order) {
        throw new Error('Order creation returned no data.');
      }

      const instructions =
        method === 'bkash'
          ? env.PAYMENT_INSTRUCTIONS_BKASH
          : method === 'nagad'
            ? env.PAYMENT_INSTRUCTIONS_NAGAD
            : 'Staff will provide manual payment instructions.';

      return interaction.reply({
        embeds: [
          embed(
            `Order #${order.order_id} Created!`,
            `**Product:** ${order.product_name}\n` +
            `**Quantity:** ${quantity}\n` +
            `**Total:** ${money(order.total_bdt)}\n` +
            `**Payment:** ${method}\n\n` +
            `**Payment Instructions:**\n${instructions}\n\n` +
            'Submit your transaction reference in your private support ticket.\n\n' +
            'Never share your OTP, PIN or password.',
            0x10b981
          )
        ],
        ephemeral: true
      });
    }

    // ======================================
    // MY ORDERS
    // ======================================

    if (cmd === 'my-orders') {
      const { data, error } = await db
        .from('orders')
        .select('id,status,total_bdt,created_at')
        .eq('discord_user_id', interaction.user.id)
        .order('created_at', { ascending: false })
        .limit(10);

      if (error) throw error;

      const orderList = (data || [])
        .map(
          (order) =>
            `#${order.id} · ${order.status} · ${money(order.total_bdt)}`
        )
        .join('\n');

      return interaction.reply({
        embeds: [
          embed(
            'Your Recent Orders',
            orderList || 'You have no orders yet.'
          )
        ],
        ephemeral: true
      });
    }

    // ======================================
    // ORDER STATUS
    // ======================================

    if (cmd === 'order-status') {
      const orderId = interaction.options.getInteger(
        'order_id',
        true
      );

      const { data, error } = await db
        .from('orders')
        .select('id,status,total_bdt,discord_user_id')
        .eq('id', orderId)
        .maybeSingle();

      if (error) throw error;

      if (
        !data ||
        (
          data.discord_user_id !== interaction.user.id &&
          !isStaff(interaction)
        )
      ) {
        return interaction.reply({
          content: 'Order not found or access denied.',
          ephemeral: true
        });
      }

      return interaction.reply({
        embeds: [
          embed(
            `Order #${orderId}`,
            `**Status:** ${data.status}\n` +
            `**Total:** ${money(data.total_bdt)}`
          )
        ],
        ephemeral: true
      });
    }

    // ======================================
    // STAFF ORDER
    // ======================================

    if (cmd === 'staff-order') {
      if (!isStaff(interaction)) {
        return interaction.reply({
          content: 'Staff only.',
          ephemeral: true
        });
      }

      const orderId = interaction.options.getInteger(
        'order_id',
        true
      );

      const status = interaction.options.getString(
        'status',
        true
      );

      const note = interaction.options.getString('note');

      const { error } = await db
        .from('orders')
        .update({
          status,
          staff_note: note,
          updated_at: new Date().toISOString()
        })
        .eq('id', orderId);

      if (error) throw error;

      const { error: eventError } = await db
        .from('order_events')
        .insert({
          order_id: orderId,
          actor_discord_id: interaction.user.id,
          event: `status:${status}`,
          note
        });

      if (eventError) throw eventError;

      return interaction.reply({
        content: `Order #${orderId} updated to ${status}.`,
        ephemeral: true
      });
    }

    // ======================================
    // SUPPORT TICKET
    // ======================================

    if (cmd === 'ticket') {
      const topic = interaction.options.getString(
        'topic',
        true
      );

      const guild = interaction.guild!;

      const category = await ensureCategory(
        guild,
        '🎫 SUPPORT & ORDERS'
      );

      const safeName = interaction.user.username
        .toLowerCase()
        .replace(/[^a-z0-9-]/g, '')
        .slice(0, 18) || 'customer';

      const channel = await guild.channels.create({
        name: `ticket-${safeName}-${interaction.user.id.slice(-4)}`,
        type: ChannelType.GuildText,
        parent: category.id,

        permissionOverwrites: [
          {
            id: guild.roles.everyone.id,
            deny: [PermissionFlagsBits.ViewChannel]
          },
          {
            id: interaction.user.id,
            allow: [
              PermissionFlagsBits.ViewChannel,
              PermissionFlagsBits.SendMessages,
              PermissionFlagsBits.ReadMessageHistory
            ]
          },
          ...(env.STAFF_ROLE_ID
            ? [
                {
                  id: env.STAFF_ROLE_ID,
                  allow: [
                    PermissionFlagsBits.ViewChannel,
                    PermissionFlagsBits.SendMessages,
                    PermissionFlagsBits.ReadMessageHistory
                  ]
                }
              ]
            : [])
        ]
      });

      await channel.send({
        embeds: [
          embed(
            'Support Ticket',
            `Opened by <@${interaction.user.id}>\n` +
            `**Topic:** ${topic}\n\n` +
            'Our staff will assist you shortly.',
            0x10b981
          )
        ]
      });

      return interaction.reply({
        content: `Your private support ticket: ${channel}`,
        ephemeral: true
      });
    }

  } catch (error) {
    console.error(
      `[LOOTKHOJ ERROR] ${interaction.commandName}:`,
      error
    );

    const message =
      'Something went wrong. Please contact staff.';

    if (interaction.replied || interaction.deferred) {
      await interaction.followUp({
        content: message,
        ephemeral: true
      }).catch(() => {});
    } else {
      await interaction.reply({
        content: message,
        ephemeral: true
      }).catch(() => {});
    }
  }
});

// ==========================================
// LOGIN
// ==========================================

client.login(env.DISCORD_TOKEN).catch((error) => {
  console.error('[LOOTKHOJ LOGIN ERROR]', error);
  process.exit(1);
});

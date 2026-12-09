import { SlashCommandBuilder } from 'discord.js';
export const commands = [
  new SlashCommandBuilder().setName('setup-store').setDescription('Create Lootkhoj store channels and panels (staff only)'),
  new SlashCommandBuilder().setName('store').setDescription('Browse available products'),
  new SlashCommandBuilder().setName('buy').setDescription('Create an order')
    .addIntegerOption(o=>o.setName('product_id').setDescription('Product ID').setRequired(true))
    .addIntegerOption(o=>o.setName('quantity').setDescription('Quantity').setMinValue(1).setMaxValue(20).setRequired(true))
    .addStringOption(o=>o.setName('payment').setDescription('Payment method').setRequired(true)
      .addChoices({name:'bKash',value:'bkash'},{name:'Nagad',value:'nagad'},{name:'Manual',value:'manual'}))
    .addStringOption(o=>o.setName('delivery_note').setDescription('UID/email/delivery requirements').setRequired(true)),
  new SlashCommandBuilder().setName('my-orders').setDescription('Show your recent orders'),
  new SlashCommandBuilder().setName('order-status').setDescription('Check order status')
    .addIntegerOption(o=>o.setName('order_id').setDescription('Order ID').setRequired(true)),
  new SlashCommandBuilder().setName('staff-order').setDescription('Staff: update order state')
    .addIntegerOption(o=>o.setName('order_id').setDescription('Order ID').setRequired(true))
    .addStringOption(o=>o.setName('status').setDescription('New status').setRequired(true)
      .addChoices({name:'Processing',value:'processing'},{name:'Paid',value:'paid'},{name:'Completed',value:'completed'},{name:'Cancelled',value:'cancelled'}))
    .addStringOption(o=>o.setName('note').setDescription('Internal/customer note').setRequired(false)),
  new SlashCommandBuilder().setName('ticket').setDescription('Open a private support ticket')
    .addStringOption(o=>o.setName('topic').setDescription('What do you need help with?').setRequired(true))
].map(c=>c.toJSON());

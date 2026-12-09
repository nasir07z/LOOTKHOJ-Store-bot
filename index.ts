import {
  Client, GatewayIntentBits, Events, EmbedBuilder, ActionRowBuilder,
  ButtonBuilder, ButtonStyle, ChannelType, PermissionFlagsBits
} from 'discord.js';
import { env } from './env.js';
import { db } from './db.js';

const client = new Client({ intents: [GatewayIntentBits.Guilds, GatewayIntentBits.GuildMembers] });
const money = (n:number)=>`৳${Number(n).toLocaleString('en-BD')}`;
const isStaff = (i:any)=>!!env.STAFF_ROLE_ID && i.member?.roles?.cache?.has(env.STAFF_ROLE_ID);
const embed = (title:string, description:string, color=0x8b5cf6)=>new EmbedBuilder()
  .setTitle(title).setDescription(description).setColor(color).setFooter({text:`${env.STORE_NAME} • Lootkhoj`}).setTimestamp();

async function ensureCategory(guild:any, name:string) {
  let c=guild.channels.cache.find((x:any)=>x.type===ChannelType.GuildCategory && x.name===name);
  if(!c) c=await guild.channels.create({name,type:ChannelType.GuildCategory});
  return c;
}
async function ensureText(guild:any, category:any, name:string, staffOnly=false) {
  let ch=guild.channels.cache.find((x:any)=>x.type===ChannelType.GuildText && x.name===name);
  if(!ch) ch=await guild.channels.create({
    name,type:ChannelType.GuildText,parent:category.id,
    permissionOverwrites: staffOnly ? [
      {id:guild.roles.everyone.id,deny:[PermissionFlagsBits.ViewChannel]},
      ...(env.STAFF_ROLE_ID?[{id:env.STAFF_ROLE_ID,allow:[PermissionFlagsBits.ViewChannel,PermissionFlagsBits.SendMessages]}]:[])
    ] : undefined
  });
  return ch;
}
client.once(Events.ClientReady, c=>console.log(`Lootkhoj online as ${c.user.tag}`));

client.on(Events.InteractionCreate, async interaction=>{
  if(!interaction.isChatInputCommand()) return;
  try {
    const cmd=interaction.commandName;
    if(cmd==='setup-store'){
      if(!isStaff(interaction)) return interaction.reply({content:'Staff only.',ephemeral:true});
      const guild=interaction.guild!;
      const store=await ensureCategory(guild,'🏪 LOOTKHOJ STORE');
      const support=await ensureCategory(guild,'🎫 SUPPORT & ORDERS');
      const reviews=await ensureCategory(guild,'⭐ FEEDBACK & REVIEWS');
      const staff=await ensureCategory(guild,'🔐 STAFF & LOGS');
      for(const n of ['gaming-currency','gaming-subscription','digital-products','digital-subscription','ott-subscription','discord-items','others']) await ensureText(guild,store,n);
      for(const n of ['order-panel','customer-support','order-logs','ticket-logs']) await ensureText(guild,support,n,n.endsWith('logs'));
      for(const n of ['submit-feedback','product-reviews','staff-reviews','store-reviews']) await ensureText(guild,reviews,n);
      for(const n of ['embed-studio','welcomer-setup','antinuke-shield','moderation-logs']) await ensureText(guild,staff,n,true);
      await interaction.reply({embeds:[embed('Store structure created','Channels/categories checked and created where missing. Configure permissions, staff role, and panel messages before opening the store.',0x10b981)],ephemeral:true});
      return;
    }
    if(cmd==='store'){
      const {data,error}=await db.from('products').select('id,name,description,price_bdt,stock,category').eq('active',true).order('category');
      if(error) throw error;
      const lines=(data||[]).map(p=>`**#${p.id} · ${p.name}** — ${money(p.price_bdt)}\n${p.description||''}\nStock: ${p.stock===null?'Unlimited':p.stock}`).join('\n\n');
      return interaction.reply({embeds:[embed(`${env.STORE_NAME} — Catalog`,lines||'No active products yet.')],ephemeral:true});
    }
    if(cmd==='buy'){
      const pid=interaction.options.getInteger('product_id',true), qty=interaction.options.getInteger('quantity',true);
      const method=interaction.options.getString('payment',true), note=interaction.options.getString('delivery_note',true);
      // Atomic stock reservation is implemented by the SQL RPC, preventing concurrent overselling.
      const {data,error}=await db.rpc('create_store_order',{p_product_id:pid,p_user_id:interaction.user.id,p_quantity:qty,p_payment_method:method,p_delivery_note:note});
      if(error) throw error;
      const order=data?.[0]||data;
      const instructions=method==='bkash'?env.PAYMENT_INSTRUCTIONS_BKASH:method==='nagad'?env.PAYMENT_INSTRUCTIONS_NAGAD:'Staff will provide manual payment instructions.';
      return interaction.reply({embeds:[embed(`Order #${order.order_id} created`,`Product: ${order.product_name}\nQuantity: ${qty}\nTotal: ${money(order.total_bdt)}\nPayment: ${method}\n\n${instructions}\n\nSubmit transaction reference in your private ticket. Never share OTP/PIN/password.`)],ephemeral:true});
    }
    if(cmd==='my-orders'){
      const {data,error}=await db.from('orders').select('id,status,total_bdt,created_at').eq('discord_user_id',interaction.user.id).order('created_at',{ascending:false}).limit(10);
      if(error) throw error;
      return interaction.reply({embeds:[embed('Your recent orders',(data||[]).map(o=>`#${o.id} · ${o.status} · ${money(o.total_bdt)}`).join('\n')||'No orders found.')],ephemeral:true});
    }
    if(cmd==='order-status'){
      const id=interaction.options.getInteger('order_id',true);
      const {data,error}=await db.from('orders').select('id,status,total_bdt,discord_user_id').eq('id',id).maybeSingle();
      if(error) throw error;
      if(!data || (data.discord_user_id!==interaction.user.id&&!isStaff(interaction))) return interaction.reply({content:'Order not found or access denied.',ephemeral:true});
      return interaction.reply({embeds:[embed(`Order #${id}`,`Status: **${data.status}**\nTotal: ${money(data.total_bdt)}`)],ephemeral:true});
    }
    if(cmd==='staff-order'){
      if(!isStaff(interaction)) return interaction.reply({content:'Staff only.',ephemeral:true});
      const id=interaction.options.getInteger('order_id',true), status=interaction.options.getString('status',true), note=interaction.options.getString('note');
      const {error}=await db.from('orders').update({status,staff_note:note,updated_at:new Date().toISOString()}).eq('id',id);
      if(error) throw error;
      await db.from('order_events').insert({order_id:id,actor_discord_id:interaction.user.id,event:`status:${status}`,note});
      return interaction.reply({content:`Order #${id} updated to ${status}.`,ephemeral:true});
    }
    if(cmd==='ticket'){
      const topic=interaction.options.getString('topic',true);
      const guild=interaction.guild!;
      const category=await ensureCategory(guild,'🎫 SUPPORT & ORDERS');
      const safe=interaction.user.username.toLowerCase().replace(/[^a-z0-9-]/g,'').slice(0,18)||'customer';
      const channel=await guild.channels.create({name:`ticket-${safe}-${interaction.user.id.slice(-4)}`,type:ChannelType.GuildText,parent:category.id,
        permissionOverwrites:[{id:guild.roles.everyone.id,deny:[PermissionFlagsBits.ViewChannel]},
          {id:interaction.user.id,allow:[PermissionFlagsBits.ViewChannel,PermissionFlagsBits.SendMessages,PermissionFlagsBits.ReadMessageHistory]},
          ...(env.STAFF_ROLE_ID?[{id:env.STAFF_ROLE_ID,allow:[PermissionFlagsBits.ViewChannel,PermissionFlagsBits.SendMessages,PermissionFlagsBits.ReadMessageHistory]}]:[])]});
      await channel.send({embeds:[embed('Support Ticket',`Opened by <@${interaction.user.id}>\nTopic: ${topic}`)]});
      await interaction.reply({content:`Your private ticket: ${channel}`,ephemeral:true});
    }
  } catch(e) {
    console.error(e);
    const msg='Something went wrong. Please contact staff; details were logged privately.';
    if(interaction.replied||interaction.deferred) await interaction.followUp({content:msg,ephemeral:true}).catch(()=>{});
    else await interaction.reply({content:msg,ephemeral:true}).catch(()=>{});
  }
});
client.login(env.DISCORD_TOKEN);

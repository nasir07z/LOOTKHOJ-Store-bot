create extension if not exists pgcrypto;

create type order_status as enum ('pending_payment','paid','processing','completed','cancelled','refunded');
create table if not exists products (
  id bigint generated always as identity primary key,
  category text not null,
  name text not null,
  description text not null default '',
  details text not null default '',
  price_bdt integer not null check(price_bdt >= 0),
  stock integer null check(stock is null or stock >= 0),
  active boolean not null default true,
  image_url text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create table if not exists orders (
  id bigint generated always as identity primary key,
  discord_user_id text not null,
  product_id bigint references products(id),
  product_name text not null,
  quantity integer not null check(quantity between 1 and 20),
  unit_price_bdt integer not null,
  total_bdt integer not null,
  payment_method text not null,
  payment_reference text,
  delivery_note text not null default '',
  status order_status not null default 'pending_payment',
  staff_note text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create table if not exists order_events (
  id bigint generated always as identity primary key,
  order_id bigint not null references orders(id) on delete cascade,
  actor_discord_id text not null,
  event text not null,
  note text,
  created_at timestamptz not null default now()
);
create table if not exists tickets (
  id bigint generated always as identity primary key,
  discord_user_id text not null,
  channel_id text,
  topic text not null,
  status text not null default 'open',
  claimed_by text,
  created_at timestamptz not null default now(),
  closed_at timestamptz
);
create table if not exists reviews (
  id bigint generated always as identity primary key,
  discord_user_id text not null,
  order_id bigint references orders(id),
  product_id bigint references products(id),
  rating integer not null check(rating between 1 and 5),
  comment text not null,
  approved boolean not null default false,
  created_at timestamptz not null default now()
);
create table if not exists store_settings (
  key text primary key,
  value jsonb not null,
  updated_at timestamptz not null default now()
);

-- Atomic order creation + finite stock reservation protects against race-condition overselling.
create or replace function create_store_order(
 p_product_id bigint, p_user_id text, p_quantity integer, p_payment_method text, p_delivery_note text
) returns table(order_id bigint, product_name text, total_bdt integer)
language plpgsql security definer set search_path=public as $$
declare p products%rowtype; new_id bigint; total integer;
begin
 if p_quantity < 1 or p_quantity > 20 then raise exception 'Quantity out of allowed range'; end if;
 select * into p from products where id=p_product_id and active=true for update;
 if not found then raise exception 'Product unavailable'; end if;
 if p.stock is not null and p.stock < p_quantity then raise exception 'Insufficient stock'; end if;
 total := p.price_bdt*p_quantity;
 if p.stock is not null then update products set stock=stock-p_quantity,updated_at=now() where id=p.id; end if;
 insert into orders(discord_user_id,product_id,product_name,quantity,unit_price_bdt,total_bdt,payment_method,delivery_note)
 values(p_user_id,p.id,p.name,p_quantity,p.price_bdt,total,p_payment_method,p_delivery_note) returning id into new_id;
 insert into order_events(order_id,actor_discord_id,event) values(new_id,p_user_id,'order_created');
 return query select new_id,p.name,total;
end $$;

-- Use RLS for user-facing Supabase clients. Bot accesses DB only server-side via service role.
alter table products enable row level security;
alter table orders enable row level security;
alter table order_events enable row level security;
alter table tickets enable row level security;
alter table reviews enable row level security;
alter table store_settings enable row level security;

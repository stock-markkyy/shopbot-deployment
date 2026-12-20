import { Finder, Supplier } from './market';
import { Nigeria } from './nigeria';
import { Library } from './shopping';
import { About, Collection, Guides } from './discover';
import { Dashboard, Profile, Wallet } from './account';
import { GuestAccess, Login, SetPassword, loginTitle } from './auth';
import { Checkout, Deposit, DepositDetail, GuestOrder, OrderDetail, Orders, guestOrderTitle } from './payments';
import { Cart, Catalogue, ErrorPage, Help, Home, Product, errorTitle } from './shop';

function screen(Component, title, soft = false) {
  return { Component, title: typeof title === 'function' ? title : () => title, soft };
}

export const pages = {
  finder: screen(Finder, 'Subscription budget finder'),
  supplier: screen(Supplier, 'Supplier applications'),
  nigeria: screen(Nigeria, "Subscription prices in Nigeria"),
  library: screen(Library, data => data.compare?'Compare plans':'Saved & recent'),
  collection: screen(Collection, data => data.collection),
  about: screen(About, 'About'),
  guides: screen(Guides, 'Buying guides'),
  index: screen(Home, 'Digital subscriptions and products'),
  catalogue: screen(Catalogue, 'Shop'),
  product: screen(Product, ({ product }) => product.name),
  cart: screen(Cart, 'Shopping cart'),
  checkout: screen(Checkout, 'Checkout'),
  login: screen(Login, loginTitle, true),
  set_password: screen(SetPassword, 'Set password', true),
  guest_access: screen(GuestAccess, 'Find your order', true),
  guest_order: screen(GuestOrder, guestOrderTitle),
  dashboard: screen(Dashboard, 'Account overview', true),
  profile: screen(Profile, 'Profile'),
  wallet: screen(Wallet, 'Wallet'),
  deposit: screen(Deposit, 'Add funds'),
  deposit_detail: screen(DepositDetail, 'Deposit details'),
  orders: screen(Orders, 'Orders'),
  order_detail: screen(OrderDetail, ({ order }) => `Order ${order.order_id}`),
  help: screen(Help, 'Help Centre'),
  error: screen(ErrorPage, errorTitle),
};

# Deploy the Stock Markkyy Website service

The Website service runs the Next.js storefront and the Flask backend in the same Railway deployment. Next.js renders the customer pages. Flask handles sessions, catalogue data, payments, wallet balances, delivery, and guest order retries. The two run on the same public domain, and Flask listens on an internal loopback port. WebAdmin remains the place to manage products, images, payment methods, and manual reviews.

## Update the existing Website service to Next.js

1. Merge the `Website` and `WebAdmin` folders into the existing repository and push them together. Website still builds from the repository root with `RAILWAY_DOCKERFILE_PATH=/Website/Dockerfile`. Leave its custom Start Command empty so the Dockerfile can start Next.js and Flask.
2. Keep the Website service's existing domain, MongoDB, Resend, Telegram credentials, storefront session key, and `STOREFRONT_URL`. The Dockerfile builds the Node.js frontend. The service's public port still uses Railway's `PORT` and the healthcheck stays at `/healthz`.
3. After both services deploy, check the storefront homepage, catalogue, sign-in, wallet, and a test order. The public address is still `https://stockmarkky.com`. The Telegram callback remains `https://stockmarkky.com/shop/auth/telegram/callback`.

If Website already runs the root-domain release, its customer session cookie stays the same. If it still runs the release under `/shop/`, customers may need to sign in again once after the move to the root address.

## Deploy alongside WebAdmin

1. Merge both folders from this update into the root of the existing repository, then commit and push. Add a **Website** service in the same Railway project and connect it to that repository. Leave its **Root Directory** blank so the build can read the shared shop code, and leave its **Start Command** blank so it uses the Dockerfile's command.
2. On **Website → Variables**, set `RAILWAY_DOCKERFILE_PATH=/Website/Dockerfile`. Copy or reference `MONGO_URI`, `DB_NAME`, `STOREFRONT_SECRET_KEY`, `STOREFRONT_RESEND_API_KEY`, `STOREFRONT_FROM_EMAIL`, `STOREFRONT_BOT_USERNAME`, `TELEGRAM_LOGIN_CLIENT_ID`, and `TELEGRAM_LOGIN_CLIENT_SECRET` from the working WebAdmin service. If you use SMTP or custom MongoDB connection settings, copy those values too. Keep these as server-side variables.
3. Deploy Website, then generate a Railway public domain under **Website → Settings → Networking**. Set its `STOREFRONT_URL` to the full generated HTTPS address and deploy those pending changes. The storefront opens at `/`. You can use `/healthz` as the service healthcheck path in **Settings → Deploy**.
4. Open the temporary address. Confirm the catalogue and artwork load and check email sign-in. Telegram wallet linking on a new domain needs that origin and its exact `/shop/auth/telegram/callback` URL in BotFather. A callback already registered for `stockmarkky.com` stays the same when the domain moves.

[Railway Dockerfile setup](https://docs.railway.com/builds/dockerfiles) · [Railway public domains](https://docs.railway.com/networking/domains/working-with-domains)

## Move stockmarkky.com

1. Keep WebAdmin's Railway-generated domain active and verify you can sign in at your existing admin path on that domain. If the bot's buyer API clients use `stockmarkky.com`, move them to the WebAdmin domain before switching the website. Their API path and keys stay the same.
2. Set `STOREFRONT_URL=https://stockmarkky.com` on Website. Move the custom domain from WebAdmin to **Website → Settings → Networking**, then update the domain's website DNS records in Hostinger using the values shown by Website. Leave the Resend DNS records in place. Wait for Railway to mark the domain as verified and confirm the site loads over HTTPS.
3. Set `STOREFRONT_EXTERNAL_URL=https://stockmarkky.com` on **WebAdmin** and deploy. WebAdmin's **Open storefront** and product previews now open Website. Requests for the storefront on the former WebAdmin hostname redirect to Website. Keep the former hostname active if it appears in old order emails.
4. Test email sign-in, linking a wallet, and checkout on `stockmarkky.com`. For email and Telegram setup, see [Storefront setup](../WebAdmin/sellingbot-main/STOREFRONT_SETUP.md).

To return to the combined deployment, remove `STOREFRONT_EXTERNAL_URL` from WebAdmin and redeploy. Move the custom domain back only after the embedded storefront works on WebAdmin's Railway domain.

## Update an existing Website deployment from /shop/

Deploy the updated code first. The Website service accepts the existing `STOREFRONT_URL=https://stockmarkky.com/shop` and uses the root address for new links. Set each service's URL as shown above after both deploys are healthy. Existing `/shop/` links redirect to the same page at its new address. Leave the Telegram callback registered as `https://stockmarkky.com/shop/auth/telegram/callback`. Customers signed in before the update may need to sign in again.

## Enable KoraPay for Nigeria

1. In WebAdmin, open **Storefront & listings → Sales & operations → Naira rate** and enable the NGN-per-USDT rate. The website stores the rate and resulting NGN amount when it creates each KoraPay invoice.
2. In Railway's **Website → Variables**, set `STOREFRONT_KORAPAY_SECRET_KEY` to the verified merchant's live secret key. Set `STOREFRONT_KORAPAY_ENABLED=1` and deploy. KoraPay appears in direct checkout and wallet funding for signed-in customers whose account country is Nigeria.
3. The Website passes `https://stockmarkky.com/payments/korapay/webhook` to Kora for new charges. The return page is `https://stockmarkky.com/payments/korapay/return`. Kora hosts the payment form and returns customers to their invoice. The website verifies the exact NGN charge with the provider before delivering an order or crediting a wallet.

[Kora Checkout Redirect](https://developers.korapay.com/docs/checkout-redirect)

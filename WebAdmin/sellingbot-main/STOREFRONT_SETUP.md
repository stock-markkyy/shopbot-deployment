# Storefront configuration

For a separate Website Railway service, start with [Website deployment](../../Website/RAILWAY_SETUP.md). Set the storefront URL, email, and Telegram login variables below on **Website** when using that service. WebAdmin continues to manage storefront settings and payment reviews.

## Combined WebAdmin and storefront deployment

Push the updated WebAdmin folder to the GitHub repository already connected to Railway. The storefront runs at `/shop/` on the same public domain as WebAdmin, with a separate customer session and the existing MongoDB catalogue and wallet. If the admin login already uses `/shop`, the storefront uses `/storefront/`.

Open the public catalogue first. Set these variables on the service that runs the storefront to enable customer sign-in and wallet linking. Use Resend over HTTPS on Free, Trial, and Hobby plans. [Railway enables SMTP on Pro and above.](https://docs.railway.com/networking/outbound-networking#email-delivery)

| Variable | Value |
|---|---|
| `STOREFRONT_URL` | The public HTTPS address without a trailing slash. For a standalone Website service use `https://your-domain.up.railway.app`. For a combined service include its mount, such as `/shop`. |
| `STOREFRONT_SECRET_KEY` | A separate random secret. Generate one with `python -c "import secrets; print(secrets.token_hex(32))"`. |
| `STOREFRONT_RESEND_API_KEY` | A Resend API key with Sending access. |
| `STOREFRONT_FROM_EMAIL` | Use `onboarding@resend.dev` to test with your Resend account email. Use a sender on your verified domain for customer emails. |
| `TELEGRAM_LOGIN_CLIENT_ID` | Login Widget client ID for the existing shop bot, from BotFather. |
| `TELEGRAM_LOGIN_CLIENT_SECRET` | The same Login Widget's client secret. |
| `STOREFRONT_BOT_USERNAME` | Optional. Add your Telegram bot username to show the top-up link. |
| `STOREFRONT_NAME` | Optional. Defaults to Stock Markkyy. |

In [BotFather](https://t.me/BotFather), choose the existing shop bot and open **Login Widget**. Add the website origin and the exact callback URL under **Allowed URLs**. For the example above, register `https://your-domain.up.railway.app` and `https://your-domain.up.railway.app/shop/auth/telegram/callback`. Follow [Telegram’s Login Widget setup](https://core.telegram.org/bots/telegram-login).

To send customer emails, open [Resend → Domains](https://resend.com/domains) and choose **Add Domain**. Enter a domain or subdomain you control. Add the DNS records Resend gives you at your DNS provider, then click **Verify DNS Records** in Resend. Once the domain is verified, set `STOREFRONT_FROM_EMAIL` on the storefront's Railway service to a sender on the verified domain, for example `orders@mail.yourdomain.com` if you verified `mail.yourdomain.com`. Review and deploy the Railway changes, then test with a customer email address that differs from your Resend login.

Your store can stay on its Railway URL. If your sending key is scoped to a domain, make sure it covers the verified sender’s domain. `onboarding@resend.dev` is for sending test emails to your own Resend account address. [Resend domain setup](https://resend.com/docs/dashboard/domains/introduction)

If you already use SMTP on a supported plan, you can instead set `STOREFRONT_SMTP_HOST`, `STOREFRONT_SMTP_PORT` (`587` for STARTTLS or `465` for SMTP over TLS), `STOREFRONT_SMTP_USER`, `STOREFRONT_SMTP_PASSWORD`, and `STOREFRONT_FROM_EMAIL`. When a Resend key is configured, the storefront sends via Resend.

After Railway redeploys, open the shop and request an email code. Link a Telegram wallet that already exists in the bot. Customers can top up on the website or in Telegram and spend the same USDT balance. Existing shop membership requirements apply at checkout. The catalogue uses enabled products with API access and USDT prices, including products linked to vendors.

Check a small test order after verifying the displayed balance and price. Delivered items appear in **Orders**. Keep Railway variables with passwords and login secrets private.

If sign-in says it is unavailable, open the storefront service's latest **Deploy Logs** and search for `Storefront email setup`. The line lists variable names and their status, with no secret values. For Resend, the secret key, Resend key, and sender should say `set`. The SMTP host can say `missing` when you use Resend.

## Website deposits

After applying the storefront update, use **WebAdmin → Payment Settings** to enable USDT (BEP20), USDT (Polygon), or Binance Pay. The website uses the saved receiving details for those methods. Customers open **Wallet → Add funds** after linking their wallet.

- For on-chain USDT, the site shows the recipient address, a QR code for that address, and the exact amount to send. Customers paste the transaction hash. The site verifies the transfer on the selected network and credits the requested amount to the shared USDT wallet.
- Binance Pay and additional website methods use manual review. Set up additional methods in **Payment Settings → Website payment methods**. Enter the customer-facing instructions and the number of units of that currency paid per USDT credited. Existing deposit references retain the instructions and rate they were created with.
- For manual payments, verify the actual recipient, amount, and transaction reference against the provider account before approving the deposit in **Payment Reviews**.

In a staging environment or with your own test account, check that Wallet shows the correct method and recipient, verify a small transfer on each network you plan to enable, and confirm the credit appears once in both the site and Telegram.

## Manage the storefront

Open **Website Storefront** from the owner account’s WebAdmin sidebar. Edit the homepage text and choose a featured product there.

Under **Products**, choose **Edit listing**, select a JPG, PNG, or WebP image up to 5 MB, and click **Save listing**. The image appears behind the product card text and on the product page. Uncheck **Show this product on the website** to hide a listing from website buyers. Product images and website settings are stored in the same MongoDB database as the shop.

## Customer accounts and guest checkout

**Create account** collects a name, email and password, then verifies the email with a one-time code. Returning customers can sign in with a password or choose **Use an email code**. Customers who joined before password sign-in can select **Forgot password?** or **Wallet → Set or change password**. They verify their email before choosing a password for their existing account.

At checkout, guests enter their email address and choose a payment method. The storefront emails a private order link before showing payment instructions. Guests can pay and open their delivery on that page. On a different device, they can request an email code to reopen their order. No Telegram wallet or shop account is needed.

Guest checkout uses the email settings and methods already configured for the storefront. Verify the sending domain before accepting customer orders through Resend. On-chain USDT transfers use the invoice’s exact amount and transaction hash. Review other methods under **WebAdmin → Payment Reviews**. Check the actual amount and recipient in the payment provider before approving. Paid guest orders appear under **Orders**. Orders that are waiting for stock retry automatically, and an order manager can check delivery from the order page.

## Storefront support

The floating **Support** button opens the Help Centre in a new tab. To show Telegram contacts there, set the support usernames under **WebAdmin → Secret Settings**.

## Customer account overview

After sign-in, customers open the account overview for their wallet balance, recent orders, deposits, and profile. The customer sidebar links to the overview, wallet, orders, and support. On smaller screens, open it with **Account menu** below the header. Use the top-right **Account → Profile** link to view account details and change a password. A sign-in started from a product checkout returns a customer with a linked wallet to that checkout.

## Shopping and account tools

Add products from their listing pages and adjust quantities in the browser’s cart. Each product checks out separately using the existing wallet or direct payment flow. Checkout rechecks current stock and pricing. The cart carries through sign-in on the same browser.

Search past orders by product or reference and filter by status under **Orders**. **Wallet → Transactions** shows recorded USDT credits and debits. **Account → Profile** lets customers update their display name. Customers can search the Help Centre for answers about checkout, wallet deposits, delivery, and account access.

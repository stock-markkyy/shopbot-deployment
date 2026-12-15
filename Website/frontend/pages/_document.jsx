import { Html, Head, Main, NextScript } from 'next/document';

export default function Document({ __NEXT_DATA__ }) {
  const nonce = __NEXT_DATA__.props.pageProps.nonce;
  return (
    <Html lang="en" suppressHydrationWarning>
      <Head nonce={nonce}>
        <script src="/assets/theme.js?v=2" nonce={nonce} />
      </Head>
      <body>
        <Main />
        <NextScript nonce={nonce} />
      </body>
    </Html>
  );
}

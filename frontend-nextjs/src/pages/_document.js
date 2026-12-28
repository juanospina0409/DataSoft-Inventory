import { Html, Head, Main, NextScript } from 'next/document';

const API_URL = process.env.NEXT_PUBLIC_API_URL;

export default function Document() {
  return (
    <Html lang="es">
      <Head>
        {/* Every page calls the API: connecting while the scripts load saves time later */}
        {API_URL && <link rel="preconnect" href={API_URL} crossOrigin="anonymous" />}
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          href="https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600;700;800&family=Plus+Jakarta+Sans:wght@300;400;500;600;700;800&display=swap"
          rel="stylesheet"
        />
      </Head>
      <body>
        <Main />
        <NextScript />
      </body>
    </Html>
  );
}

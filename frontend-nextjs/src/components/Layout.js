import { useEffect, useState } from 'react';
import { useRouter } from 'next/router';
import Navbar from './Navbar';
import { wakeFastapi } from '../lib/api';
import { hasSession } from '../lib/session';

const PUBLIC_PAGES = ['/login', '/register'];

// The first page must start like the HTML from the server, which does not know the session
let isFirstPage = true;

/** Frame of every page. Shows it only once it knows that the user can be there. */
export default function Layout({ children }) {
  const router = useRouter();
  const isPublicPage = PUBLIC_PAGES.includes(router.pathname);
  // From the second page on, it is checked right away: waiting showed the spinner on every page
  const [ready, setReady] = useState(() => !isFirstPage && hasSession() !== isPublicPage);

  useEffect(() => {
    if (isFirstPage) wakeFastapi();
    isFirstPage = false;
    // In a microtask, because an effect must not change the state synchronously
    queueMicrotask(() => {
      if (hasSession() !== isPublicPage) setReady(true);
      else router.push(isPublicPage ? '/' : '/login');
    });
  }, [router, isPublicPage]);

  if (!ready) {
    return (
      <div className="page-loader">
        <div className="spinner" />
        <span>Cargando inventario...</span>
      </div>
    );
  }

  return (
    <div className="app-container">
      {!isPublicPage && <Navbar />}
      <main className={isPublicPage ? '' : 'main-content'}>{children}</main>
    </div>
  );
}

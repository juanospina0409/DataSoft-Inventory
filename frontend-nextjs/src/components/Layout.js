import { useEffect, useState } from 'react';
import { useRouter } from 'next/router';
import Navbar from './Navbar';
import { hasSession } from '../lib/session';

const PUBLIC_PAGES = ['/login', '/register'];

/** Frame of every page. Shows it only once it knows that the user can be there. */
export default function Layout({ children }) {
  const router = useRouter();
  const [ready, setReady] = useState(false);
  const isPublicPage = PUBLIC_PAGES.includes(router.pathname);

  useEffect(() => {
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

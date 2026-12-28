import Link from 'next/link';
import { useRouter } from 'next/router';
import { Box, Building2, ClipboardList, Cpu, DatabaseBackup, LogOut } from 'lucide-react';
import { django } from '../lib/api';
import { endSession, useUser } from '../lib/session';

const LINKS = [
  { href: '/', label: 'Dashboard' },
  { href: '/empresas', label: 'Empresas', Icon: Building2 },
  { href: '/productos', label: 'Productos', Icon: Box },
  { href: '/inventario', label: 'Inventario', Icon: ClipboardList },
  { href: '/copiloto', label: 'IA & Auditoría', Icon: Cpu },
  { href: '/copias', label: 'Copias', Icon: DatabaseBackup, mainAccountOnly: true },
];

export default function Navbar() {
  const router = useRouter();
  const user = useUser();

  const handleLogout = () => {
    // Without waiting: if the server is asleep or fails, the user leaves anyway
    django('/api/auth/logout/', { method: 'POST' }).catch(() => {});
    endSession();
    router.push('/login');
  };

  return (
    <nav className="navbar">
      <div className="navbar-inner">
        <Link href="/" className="brand">
          <Box size={22} style={{ stroke: '#6366f1' }} />
          <span>DataSoft Inventory</span>
        </Link>

        <div className="nav-links">
          {LINKS.filter((link) => !link.mainAccountOnly || user.esPrincipal).map(
            ({ href, label, Icon }) => (
              <Link
                key={href}
                href={href}
                className={`nav-link ${router.pathname === href ? 'active' : ''}`}
              >
                <span className="nav-link-content">
                  {Icon && <Icon size={16} />} {label}
                </span>
              </Link>
            )
          )}
        </div>

        <div className="user-profile">
          <span className={`role-badge ${user.isAdmin ? 'admin' : 'externo'}`}>{user.rol}</span>
          <span className="user-email">{user.correo}</span>
          <button
            onClick={handleLogout}
            className="btn btn-outline btn-sm btn-logout"
            title="Cerrar Sesión"
          >
            <LogOut size={15} />
            <span>Salir</span>
          </button>
        </div>
      </div>
    </nav>
  );
}

import Head from 'next/head';
import { Box, Building2 } from 'lucide-react';
import Alert from '../components/Alert';
import Layout from '../components/Layout';
import QuickAction from '../components/QuickAction';
import { django } from '../lib/api';
import { useUser } from '../lib/session';
import { useLoader } from '../lib/useLoader';

const loadSummary = () => django('/api/summary/');

function describeAccess({ isAdmin, esPrincipal }) {
  if (!isAdmin) {
    return 'Puedes navegar y visualizar la información del inventario de empresas como visitante.';
  }
  return esPrincipal
    ? 'Tienes control total sobre el inventario, incluyendo el registro, edición y eliminación de empresas y productos.'
    : 'Puedes registrar empresas y productos, y editar o eliminar los que hayas creado tú.';
}

export default function Home() {
  const user = useUser();
  const { data: totals, loading, error } = useLoader(loadSummary, {});
  const show = (total) => (loading ? '...' : (total ?? '—'));

  return (
    <Layout>
      <Head>
        <title>Dashboard - DataSoft Inventory</title>
      </Head>

      <div className="page-header dashboard-header">
        <div>
          <h1 className="page-title">Dashboard</h1>
          <p className="page-subtitle">Bienvenido de nuevo a tu panel de control de inventario</p>
        </div>
      </div>

      <div className="welcome-card">
        <h2>
          Hola, <span style={{ color: 'var(--primary)' }}>{user.correo}</span>
        </h2>
        <p>
          Tu nivel de acceso actual es{' '}
          <span className={`role-badge ${user.isAdmin ? 'admin' : 'externo'}`}>{user.rol}</span>.{' '}
          {describeAccess(user)}
        </p>
      </div>

      <Alert>{error}</Alert>

      <div className="dashboard-grid">
        <div className="stat-card">
          <div className="stat-icon">
            <Building2 size={24} />
          </div>
          <div className="stat-info">
            <h3>Empresas</h3>
            <p>{show(totals.empresas)}</p>
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-icon green">
            <Box size={24} />
          </div>
          <div className="stat-info">
            <h3>Productos</h3>
            <p>{show(totals.productos)}</p>
          </div>
        </div>
      </div>

      <h2 className="quick-actions-title">Acciones Rápidas</h2>
      <div className="quick-actions">
        <QuickAction href="/empresas" title="Ver Empresas">
          Lista de socios y proveedores
        </QuickAction>
        <QuickAction href="/productos" title="Ver Productos">
          Administrar el catálogo de productos
        </QuickAction>
        <QuickAction href="/inventario" title="Reporte de Inventario">
          Exportación de PDF y envío de emails
        </QuickAction>
        <QuickAction href="/copiloto" title="Copiloto IA & Ledger">
          Verificar Blockchain y sugerir con IA
        </QuickAction>
      </div>
    </Layout>
  );
}

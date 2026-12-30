import { useState } from 'react';
import Head from 'next/head';
import { Building2, Plus } from 'lucide-react';
import Alert from '../components/Alert';
import CompanyForm from '../components/CompanyForm';
import Layout from '../components/Layout';
import OwnBadge from '../components/OwnBadge';
import { EmptyState, Loading } from '../components/Placeholders';
import RowActions from '../components/RowActions';
import { django } from '../lib/api';
import { loadCompanies } from '../lib/loaders';
import { useUser } from '../lib/session';
import { useLoader } from '../lib/useLoader';

export default function Empresas() {
  const { isAdmin } = useUser();
  const { data: companies, loading, error, reload } = useLoader(loadCompanies, []);
  const [deleteError, setDeleteError] = useState(null);
  const [form, setForm] = useState(null); // { company } while the window is open

  const handleSaved = () => {
    setForm(null);
    reload();
  };

  const handleDelete = async ({ nit, nombre }) => {
    const question = `¿Está seguro de que desea eliminar la empresa ${nombre}? Se eliminarán todos sus productos asociados.`;
    if (!confirm(question)) return;
    setDeleteError(null);
    try {
      await django(`/api/empresas/${encodeURIComponent(nit)}/`, { method: 'DELETE' });
      reload();
    } catch (err) {
      setDeleteError(err);
    }
  };

  return (
    <Layout>
      <Head>
        <title>Empresas - DataSoft Inventory</title>
      </Head>

      <div className="page-header">
        <div>
          <h1 className="page-title">Empresas</h1>
          <p className="page-subtitle">Visualización y gestión de las empresas registradas</p>
        </div>
        {isAdmin && (
          <button onClick={() => setForm({})} className="btn btn-primary btn-auto">
            <Plus size={18} />
            <span>Registrar Empresa</span>
          </button>
        )}
      </div>

      <Alert>{error || deleteError}</Alert>

      {loading ? (
        <Loading>Cargando listado...</Loading>
      ) : companies.length === 0 ? (
        <EmptyState
          icon={Building2}
          hint={isAdmin && 'Utiliza el botón de arriba para registrar una nueva.'}
        >
          No hay empresas registradas en el sistema.
        </EmptyState>
      ) : (
        <div className="table-container">
          <div className="table-responsive">
            <table className="data-table">
              <thead>
                <tr>
                  <th>NIT</th>
                  <th>Nombre</th>
                  <th>Dirección</th>
                  <th>Teléfono</th>
                  {isAdmin && <th className="cell-right">Acciones</th>}
                </tr>
              </thead>
              <tbody>
                {companies.map((company) => (
                  <tr key={company.nit}>
                    <td className="cell-key">{company.nit}</td>
                    <td className="cell-name">
                      {company.nombre}
                      {company.es_propio && <OwnBadge />}
                    </td>
                    <td>{company.direccion}</td>
                    <td>{company.telefono}</td>
                    {isAdmin && (
                      <td className="cell-right">
                        <RowActions
                          editable={company.puede_editar}
                          onEdit={() => setForm({ company })}
                          onDelete={() => handleDelete(company)}
                        />
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {form && (
        <CompanyForm company={form.company} onClose={() => setForm(null)} onSaved={handleSaved} />
      )}
    </Layout>
  );
}

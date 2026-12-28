import { useState } from 'react';
import Head from 'next/head';
import { RotateCcw } from 'lucide-react';
import Alert from '../components/Alert';
import Layout from '../components/Layout';
import { Loading } from '../components/Placeholders';
import { django } from '../lib/api';
import { useLoader } from '../lib/useLoader';

const MAX_HOURS_WITHOUT_BACKUP = 48;

/** Date of the last daily backup, only if it is too old. The list comes newest first. */
function findOverdueBackup(backups) {
  const last = backups.find((backup) => backup.tipo === 'Diaria');
  const hours = last ? (Date.now() - new Date(last.creada)) / 3_600_000 : 0;
  return hours > MAX_HOURS_WITHOUT_BACKUP ? last.creada : null;
}

const loadBackups = async () => {
  const backups = await django('/api/copias/');
  return { backups, overdueSince: findOverdueBackup(backups) };
};

const formatDate = (date) =>
  new Date(date).toLocaleString('es-CO', { dateStyle: 'long', timeStyle: 'short' });

export default function Copias() {
  const { data, loading, error, reload } = useLoader(loadBackups, { backups: [] });
  const { backups, overdueSince } = data;
  const [restoringId, setRestoringId] = useState(null);
  const [status, setStatus] = useState(null); // { type, message }

  const handleRestore = async (backup) => {
    const question = `¿Restaurar la copia del ${formatDate(backup.creada)}? Se recuperará lo eliminado y se desharán los cambios posteriores. Lo que se creó después no se borra.`;
    if (!confirm(question)) return;

    setRestoringId(backup.id);
    setStatus(null);
    try {
      const { omitidos } = await django(`/api/copias/${backup.id}/restaurar/`, { method: 'POST' });
      const skipped = omitidos.length
        ? ` No se restauraron estos códigos porque ahora los usa otro producto: ${omitidos.join(', ')}.`
        : '';
      setStatus({ type: 'success', message: `Copia restaurada.${skipped}` });
      reload();
    } catch (err) {
      setStatus({ type: 'danger', message: err.message });
    } finally {
      setRestoringId(null);
    }
  };

  return (
    <Layout>
      <Head>
        <title>Copias de seguridad - DataSoft Inventory</title>
      </Head>

      <div className="page-header">
        <div>
          <h1 className="page-title">Copias de seguridad</h1>
          <p className="page-subtitle">
            Se guarda una copia diaria de empresas y productos, y se conservan las últimas 14. Antes
            de restaurar se guarda otra del estado actual, por si quieres deshacerlo.
          </p>
        </div>
      </div>

      {overdueSince && (
        <Alert>
          La última copia diaria se hizo el {formatDate(overdueSince)}, hace más de{' '}
          {MAX_HOURS_WITHOUT_BACKUP} horas. Revisa en GitHub Actions que la tarea «Copia de
          seguridad diaria» siga activa.
        </Alert>
      )}
      <Alert>{error}</Alert>
      <Alert type={status?.type}>{status?.message}</Alert>

      {loading ? (
        <Loading>Cargando copias...</Loading>
      ) : backups.length === 0 ? (
        !error && <Loading>Todavía no hay copias.</Loading>
      ) : (
        <div className="table-container">
          <div className="table-responsive">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Fecha</th>
                  <th>Tipo</th>
                  <th>Empresas</th>
                  <th>Productos</th>
                  <th className="cell-right">Acciones</th>
                </tr>
              </thead>
              <tbody>
                {backups.map((backup) => (
                  <tr key={backup.id}>
                    <td className="cell-name">{formatDate(backup.creada)}</td>
                    <td>{backup.tipo}</td>
                    <td>{backup.total_empresas}</td>
                    <td>{backup.total_productos}</td>
                    <td>
                      <div className="action-buttons row-actions">
                        <button
                          onClick={() => handleRestore(backup)}
                          className="btn btn-outline btn-sm"
                          disabled={restoringId !== null}
                        >
                          <RotateCcw size={14} />
                          <span>{restoringId === backup.id ? 'Restaurando...' : 'Restaurar'}</span>
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </Layout>
  );
}

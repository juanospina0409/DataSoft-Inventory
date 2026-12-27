import { useCallback, useEffect, useState } from 'react';
import Head from 'next/head';
import Layout from '../components/Layout';
import { AlertCircle, CheckCircle2, RotateCcw } from 'lucide-react';

const DJANGO_URL = process.env.NEXT_PUBLIC_API_URL;
const MAX_HOURS_WITHOUT_BACKUP = 48;

function llamar(ruta, method = 'GET') {
  return fetch(`${DJANGO_URL}/api/copias/${ruta}`, {
    method,
    headers: { Authorization: `Token ${localStorage.getItem('token')}` },
  });
}

const formatearFecha = (fecha) =>
  new Date(fecha).toLocaleString('es-CO', { dateStyle: 'long', timeStyle: 'short' });

/** Date of the last daily backup, only if it is too old. The list comes newest first. */
function findOverdueBackup(backups) {
  const last = backups.find((backup) => backup.tipo === 'Diaria');
  const hours = last ? (Date.now() - new Date(last.creada)) / 3_600_000 : 0;
  return hours > MAX_HOURS_WITHOUT_BACKUP ? last.creada : null;
}

export default function Copias() {
  const [copias, setCopias] = useState([]);
  const [overdueSince, setOverdueSince] = useState(null);
  const [loading, setLoading] = useState(true);
  const [restaurando, setRestaurando] = useState(null);
  const [estado, setEstado] = useState(null); // { tipo: 'success' | 'danger', msg: '' }

  const fetchCopias = useCallback(async () => {
    try {
      const res = await llamar('');
      const data = await res.json();
      if (res.ok) {
        setCopias(data);
        setOverdueSince(findOverdueBackup(data));
      } else {
        setEstado({ tipo: 'danger', msg: data.detail || 'No se pudieron cargar las copias' });
      }
    } catch (err) {
      console.error(err);
      setEstado({ tipo: 'danger', msg: 'Error de conexión con el backend' });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    queueMicrotask(() => {
      fetchCopias();
    });
  }, [fetchCopias]);

  const handleRestaurar = async (copia) => {
    if (
      !confirm(
        `¿Restaurar la copia del ${formatearFecha(copia.creada)}? Se recuperará lo eliminado y se desharán los cambios posteriores. Lo que se creó después no se borra.`
      )
    ) {
      return;
    }

    setRestaurando(copia.id);
    setEstado(null);
    try {
      const res = await llamar(`${copia.id}/restaurar/`, 'POST');
      const data = await res.json();
      if (res.ok) {
        const omitidos = data.omitidos.length
          ? ` No se restauraron estos códigos porque ahora los usa otro producto: ${data.omitidos.join(', ')}.`
          : '';
        setEstado({ tipo: 'success', msg: `Copia restaurada.${omitidos}` });
        fetchCopias();
      } else {
        setEstado({ tipo: 'danger', msg: data.detail || 'No se pudo restaurar la copia' });
      }
    } catch (err) {
      console.error(err);
      setEstado({ tipo: 'danger', msg: 'Error de conexión con el backend' });
    } finally {
      setRestaurando(null);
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
        <div className="alert alert-danger">
          <AlertCircle size={18} />
          <span>
            La última copia diaria se hizo el {formatearFecha(overdueSince)}, hace más de{' '}
            {MAX_HOURS_WITHOUT_BACKUP} horas. Revisa en GitHub Actions que la tarea «Copia de
            seguridad diaria» siga activa.
          </span>
        </div>
      )}

      {estado && (
        <div className={`alert alert-${estado.tipo}`}>
          {estado.tipo === 'success' ? <CheckCircle2 size={18} /> : <AlertCircle size={18} />}
          <span>{estado.msg}</span>
        </div>
      )}

      {loading ? (
        <div style={{ textAlign: 'center', padding: '3rem', color: 'var(--text-muted)' }}>
          Cargando copias...
        </div>
      ) : copias.length === 0 ? (
        <p style={{ textAlign: 'center', padding: '3rem', color: 'var(--text-muted)' }}>
          Todavía no hay copias. La primera se creará esta madrugada.
        </p>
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
                  <th style={{ textAlign: 'right' }}>Acciones</th>
                </tr>
              </thead>
              <tbody>
                {copias.map((copia) => (
                  <tr key={copia.id}>
                    <td style={{ color: 'var(--text-main)', fontWeight: '600' }}>
                      {formatearFecha(copia.creada)}
                    </td>
                    <td>{copia.tipo}</td>
                    <td>{copia.total_empresas}</td>
                    <td>{copia.total_productos}</td>
                    <td>
                      <div className="action-buttons" style={{ justifyContent: 'flex-end' }}>
                        <button
                          onClick={() => handleRestaurar(copia)}
                          className="btn btn-outline btn-sm"
                          style={{ width: 'auto' }}
                          disabled={restaurando !== null}
                        >
                          <RotateCcw size={14} />
                          <span>{restaurando === copia.id ? 'Restaurando...' : 'Restaurar'}</span>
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

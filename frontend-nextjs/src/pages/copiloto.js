import { useCallback, useEffect, useState } from 'react';
import Head from 'next/head';
import Layout from '../components/Layout';
import { llamarMicroservicio, mensajeDeError } from '../lib/microservicio';
import {
  AlertCircle,
  AlertTriangle,
  Cpu,
  ShieldCheck,
  ShieldAlert,
  Sparkles,
  RefreshCw,
  Layers,
} from 'lucide-react';

const LEDGER_STATUS = {
  checking: { color: '148, 163, 184', Icon: RefreshCw, text: 'Verificando la cadena...' },
  unverified: {
    color: '245, 158, 11',
    Icon: AlertTriangle,
    text: 'No se pudo verificar la cadena. Intenta de nuevo en un momento.',
  },
  valid: {
    color: '16, 185, 129',
    Icon: ShieldCheck,
    text: 'Cadena íntegra: coincide con sus hashes y con su sello.',
  },
  alerted: {
    color: '245, 158, 11',
    Icon: AlertTriangle,
    text: 'La cadena coincide, pero su historial registra modificaciones hechas fuera de la aplicación. Busca los bloques ALERTA_SELLO.',
  },
  altered: {
    color: '239, 68, 68',
    Icon: ShieldAlert,
    text: '¡Advertencia! La cadena fue modificada fuera de la aplicación.',
  },
};

export default function Copiloto() {
  const [ledger, setLedger] = useState({ chain: [], length: 0 });
  const [ledgerStatus, setLedgerStatus] = useState('checking'); // Key of LEDGER_STATUS

  // AI Playground State
  const [aiName, setAiName] = useState('');
  const [aiFeatures, setAiFeatures] = useState('');
  const [aiResult, setAiResult] = useState('');
  const [aiError, setAiError] = useState('');
  const [aiRestantes, setAiRestantes] = useState(null);
  const [aiLoading, setAiLoading] = useState(false);

  const fetchLedger = useCallback(async () => {
    setLedgerStatus('checking');
    try {
      const res = await llamarMicroservicio('/api/micro/blockchain/ledger');
      if (!res.ok) throw new Error(`Ledger responded ${res.status}`);
      const data = await res.json();
      setLedger(data);
      if (!data.is_valid) setLedgerStatus('altered');
      else setLedgerStatus(data.alerts > 0 ? 'alerted' : 'valid');
    } catch (err) {
      console.error('Error fetching blockchain ledger:', err);
      setLedgerStatus('unverified');
    }
  }, []);

  useEffect(() => {
    queueMicrotask(() => {
      fetchLedger();
    });
  }, [fetchLedger]);

  const handleAISubmit = async (e) => {
    e.preventDefault();
    if (!aiName) return;

    setAiLoading(true);
    setAiResult('');
    setAiError('');

    try {
      const res = await llamarMicroservicio('/api/micro/ai/suggest', {
        nombre: aiName,
        caracteristicas: aiFeatures || 'Sin especificar',
      });

      if (res.ok) {
        const data = await res.json();
        setAiResult(data.suggested);
        setAiRestantes(data.restantes);
      } else {
        setAiError(await mensajeDeError(res, 'Error al procesar la sugerencia'));
      }
    } catch (err) {
      console.error(err);
      setAiError('Error de conexión con el microservicio de IA');
    } finally {
      setAiLoading(false);
    }
  };

  const { color: statusColor, Icon: StatusIcon, text: statusText } = LEDGER_STATUS[ledgerStatus];

  return (
    <Layout>
      <Head>
        <title>IA y Auditoría Blockchain - DataSoft Inventory</title>
      </Head>

      <div className="page-header">
        <div>
          <h1 className="page-title">IA y Auditoría Blockchain</h1>
          <p className="page-subtitle">
            Funcionalidad novedosa integrada en el flujo del sistema (Requerimiento g)
          </p>
        </div>
      </div>

      <div className="copilot-section">
        {/* Lado Izquierdo: Playground de IA */}
        <div
          className="glow-card"
          style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}
        >
          <h2
            style={{
              fontSize: '1.3rem',
              fontWeight: '800',
              display: 'flex',
              alignItems: 'center',
              gap: '0.5rem',
            }}
          >
            <Sparkles size={20} style={{ color: 'var(--primary)' }} />
            <span>Asistente Copiloto de IA</span>
          </h2>
          <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem', lineHeight: '1.5' }}>
            Esta herramienta utiliza un modelo de Lenguaje de Inteligencia Artificial para optimizar
            descripciones. Está integrado en el botón <strong>Optimizar con IA</strong> del
            formulario de registro de productos, pero puedes probarlo de manera independiente en
            este laboratorio:
          </p>

          <form
            onSubmit={handleAISubmit}
            style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}
          >
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label className="form-label" htmlFor="aiName">
                Nombre de Producto Ejemplo
              </label>
              <input
                id="aiName"
                type="text"
                className="form-control"
                placeholder="Ej: Teclado Mecánico RGB Pro"
                value={aiName}
                onChange={(e) => setAiName(e.target.value)}
                required
              />
            </div>

            <div className="form-group" style={{ marginBottom: 0 }}>
              <label className="form-label" htmlFor="aiFeatures">
                Características en bruto
              </label>
              <textarea
                id="aiFeatures"
                className="form-control"
                style={{ minHeight: '80px', resize: 'vertical' }}
                placeholder="Ej: switches cherry brown, bateria recargable, Bluetooth 5.1"
                value={aiFeatures}
                onChange={(e) => setAiFeatures(e.target.value)}
              />
            </div>

            <button
              type="submit"
              className="btn btn-primary"
              style={{ width: 'auto', alignSelf: 'flex-start' }}
              disabled={aiLoading}
            >
              <Cpu size={16} />
              <span>{aiLoading ? 'Procesando con IA...' : 'Generar Sugerencia'}</span>
            </button>
          </form>

          {aiError && (
            <div className="alert alert-danger">
              <AlertCircle size={18} />
              <span>{aiError}</span>
            </div>
          )}

          {aiResult && (
            <div
              style={{
                background: 'rgba(99, 102, 241, 0.05)',
                border: '1px solid rgba(99, 102, 241, 0.2)',
                borderRadius: '0.75rem',
                padding: '1.25rem',
                marginTop: '0.5rem',
              }}
            >
              <h4
                style={{
                  fontSize: '0.85rem',
                  fontWeight: '700',
                  color: 'var(--primary)',
                  textTransform: 'uppercase',
                  marginBottom: '0.5rem',
                }}
              >
                Descripción sugerida por la IA:
              </h4>
              <p style={{ fontSize: '0.95rem', lineHeight: '1.5', color: 'var(--text-main)' }}>
                {aiResult}
              </p>
              <p style={{ fontSize: '0.8rem', marginTop: '0.75rem', color: 'var(--text-muted)' }}>
                Sugerencias restantes hoy: {aiRestantes}
              </p>
            </div>
          )}
        </div>

        {/* Lado Derecho: Libro de Auditoría Criptográfica (Blockchain) */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
          <div className="glow-card" style={{ borderTop: '3px solid var(--secondary)' }}>
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                marginBottom: '1rem',
              }}
            >
              <h2
                style={{
                  fontSize: '1.25rem',
                  fontWeight: '800',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '0.5rem',
                }}
              >
                <Layers size={18} style={{ color: 'var(--secondary)' }} />
                <span>Auditoría Blockchain</span>
              </h2>
              <button
                onClick={fetchLedger}
                className="btn btn-outline btn-sm"
                style={{ width: 'auto', padding: '0.35rem 0.5rem' }}
                title="Sincronizar Ledger"
              >
                <RefreshCw size={14} />
              </button>
            </div>

            <p
              style={{
                color: 'var(--text-muted)',
                fontSize: '0.85rem',
                lineHeight: '1.5',
                marginBottom: '1.5rem',
              }}
            >
              Cada creación, edición o eliminación de empresas y productos queda registrada en la
              base de datos. Los bloques están enlazados con hashes SHA-256 y el último lleva un
              sello firmado. FastAPI verifica la cadena completa cada vez que se abre esta página.
            </p>

            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '0.75rem',
                padding: '0.75rem 1rem',
                background: `rgba(${statusColor}, 0.1)`,
                border: `1px solid rgba(${statusColor}, 0.2)`,
                borderRadius: '0.75rem',
                color: `rgb(${statusColor})`,
                fontSize: '0.9rem',
                fontWeight: '600',
              }}
            >
              <StatusIcon size={20} style={{ flexShrink: 0 }} />
              <span>{statusText}</span>
            </div>

            <div
              style={{
                marginTop: '1rem',
                fontSize: '0.85rem',
                color: 'var(--text-muted)',
              }}
            >
              Total Bloques: <strong>{ledger.length}</strong>
            </div>
          </div>

          <div style={{ maxHeight: '400px', overflowY: 'auto', paddingRight: '0.5rem' }}>
            <h3
              style={{
                fontSize: '0.95rem',
                fontWeight: '800',
                color: 'var(--text-muted)',
                marginBottom: '1rem',
                textTransform: 'uppercase',
              }}
            >
              Historial de Bloques
            </h3>

            {ledgerStatus === 'checking' ? (
              <div
                style={{
                  color: 'var(--text-muted)',
                  fontSize: '0.9rem',
                  textAlign: 'center',
                  padding: '1rem',
                }}
              >
                Cargando cadena...
              </div>
            ) : (
              <div className="blockchain-timeline">
                {ledger.chain
                  .slice()
                  .reverse()
                  .map((block) => (
                    <div
                      key={block.index}
                      className={`blockchain-node ${block.index === 0 ? 'genesis' : ''}`}
                    >
                      <div className="node-header">
                        <span
                          className="node-title"
                          style={{
                            color: block.index === 0 ? 'var(--primary)' : 'var(--secondary)',
                          }}
                        >
                          Bloque #{block.index}: {block.action}
                        </span>
                        <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                          {new Date(block.timestamp * 1000).toLocaleString('es-CO', {
                            dateStyle: 'medium',
                            timeStyle: 'short',
                          })}
                        </span>
                      </div>
                      <div style={{ marginBottom: '0.5rem' }}>
                        <span
                          className="form-label"
                          style={{ display: 'inline', fontSize: '0.75rem', marginRight: '0.5rem' }}
                        >
                          Detalle:
                        </span>
                        <span className="node-body" style={{ color: 'var(--text-main)' }}>
                          {block.details}
                        </span>
                      </div>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '0.15rem' }}>
                        <div>
                          <span
                            className="form-label"
                            style={{
                              display: 'inline',
                              fontSize: '0.75rem',
                              marginRight: '0.5rem',
                            }}
                          >
                            Hash:
                          </span>
                          <span className="node-hash">{block.hash.substring(0, 16)}...</span>
                        </div>
                        {block.index > 0 && (
                          <div>
                            <span
                              className="form-label"
                              style={{
                                display: 'inline',
                                fontSize: '0.75rem',
                                marginRight: '0.5rem',
                              }}
                            >
                              Prev Hash:
                            </span>
                            <span className="node-hash">
                              {block.previous_hash.substring(0, 16)}...
                            </span>
                          </div>
                        )}
                      </div>
                    </div>
                  ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </Layout>
  );
}

import { useState } from 'react';
import { AlertTriangle, Layers, RefreshCw, ShieldAlert, ShieldCheck } from 'lucide-react';
import { fastapi } from '../lib/api';
import { useLoader } from '../lib/useLoader';

const STATUS = {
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

const loadLedger = () => fastapi('/api/micro/blockchain/ledger');
const NO_BLOCKS = { chain: [], length: 0 };

function statusOf(ledger, checking, error) {
  if (checking) return 'checking';
  if (error) return 'unverified';
  if (!ledger.is_valid) return 'altered';
  return ledger.alerts > 0 ? 'alerted' : 'valid';
}

function Block({ block }) {
  const isGenesis = block.index === 0;
  const date = new Date(block.timestamp * 1000).toLocaleString('es-CO', {
    dateStyle: 'medium',
    timeStyle: 'short',
  });

  return (
    <div className={`blockchain-node ${isGenesis ? 'genesis' : ''}`}>
      <div className="node-header">
        <span className="node-title">
          Bloque #{block.index}: {block.action}
        </span>
        <span className="node-date">{date}</span>
      </div>
      <div className="node-detail">
        <span className="node-label">Detalle:</span>
        <span className="node-body">{block.details}</span>
      </div>
      <div className="node-hashes">
        <div>
          <span className="node-label">Hash:</span>
          <span className="node-hash">{block.hash.substring(0, 16)}...</span>
        </div>
        {!isGenesis && (
          <div>
            <span className="node-label">Prev Hash:</span>
            <span className="node-hash">{block.previous_hash.substring(0, 16)}...</span>
          </div>
        )}
      </div>
    </div>
  );
}

export default function AuditLedger() {
  // Never from the cache: the page promises to verify the chain every time it is opened
  const { data: ledger, loading, error, reload } = useLoader(loadLedger, NO_BLOCKS, { maxAge: 0 });
  const [refreshing, setRefreshing] = useState(false);
  const checking = loading || refreshing;
  const { color, Icon, text } = STATUS[statusOf(ledger, checking, error)];

  const refresh = async () => {
    setRefreshing(true);
    await reload();
    setRefreshing(false);
  };

  return (
    <div className="audit-column">
      <div className="glow-card audit-card">
        <div className="audit-header">
          <h2 className="section-title section-title-sm">
            <Layers size={18} style={{ color: 'var(--secondary)' }} />
            <span>Auditoría Blockchain</span>
          </h2>
          <button
            onClick={refresh}
            className="btn btn-outline btn-sm btn-icon"
            title="Sincronizar Ledger"
          >
            <RefreshCw size={14} />
          </button>
        </div>

        <p className="section-text section-text-sm">
          Cada creación, edición o eliminación de empresas y productos queda registrada en la base
          de datos. Los bloques están enlazados con hashes SHA-256 y el último lleva un sello
          firmado. FastAPI verifica la cadena completa cada vez que se abre esta página.
        </p>

        <div className="audit-status" style={{ '--status-color': color }}>
          <Icon size={20} />
          <span>{text}</span>
        </div>
        <p className="audit-total">
          Total Bloques: <strong>{ledger.length}</strong>
        </p>
      </div>

      <div className="audit-history">
        <h3>Historial de Bloques</h3>
        {checking ? (
          <div className="audit-loading">Cargando cadena...</div>
        ) : (
          <div className="blockchain-timeline">
            {[...ledger.chain].reverse().map((block) => (
              <Block key={block.index} block={block} />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

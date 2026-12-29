import { formatDate } from '../lib/dates';
import { Loading } from './Placeholders';

const TYPE_LABELS = { entrada: 'Entrada', salida: 'Salida', ajuste: 'Ajuste' };
const MAX_SHOWN = 100; // The API sends the most recent ones

const withSign = (change) => (change > 0 ? `+${change}` : change);

export default function MovementHistory({ movements, loading }) {
  if (loading) return <Loading>Cargando movimientos...</Loading>;
  if (movements.length === 0) return <Loading>Este producto no tiene movimientos.</Loading>;

  return (
    <>
      <div className="movement-history">
        <table className="data-table">
          <thead>
            <tr>
              <th>Fecha</th>
              <th>Tipo</th>
              <th className="cell-right">Cambio</th>
              <th className="cell-right">Stock</th>
              <th>Motivo</th>
              <th>Usuario</th>
            </tr>
          </thead>
          <tbody>
            {movements.map((movement) => (
              <tr key={movement.id}>
                <td className="cell-date">{formatDate(movement.fecha, 'short')}</td>
                <td>{TYPE_LABELS[movement.tipo]}</td>
                <td className={`cell-right ${movement.cambio > 0 ? 'stock-in' : 'stock-out'}`}>
                  {withSign(movement.cambio)}
                </td>
                <td className="cell-right cell-name">{movement.saldo}</td>
                <td>{movement.motivo || '—'}</td>
                {/* The ID, as in the audit: the email of another user is not shown */}
                <td>{movement.usuario ? `#${movement.usuario}` : 'Sistema'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {movements.length === MAX_SHOWN && (
        <p className="form-hint">Se muestran los {MAX_SHOWN} movimientos más recientes.</p>
      )}
    </>
  );
}

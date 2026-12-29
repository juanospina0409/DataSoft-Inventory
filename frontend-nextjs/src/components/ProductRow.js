import { History } from 'lucide-react';
import OwnBadge from './OwnBadge';
import PriceList from './PriceList';
import RowActions from './RowActions';

export default function ProductRow({ product, selected, onToggle, onMovements, onEdit, onDelete }) {
  return (
    <tr>
      <td className="cell-checkbox">
        {product.puede_editar && (
          <input
            type="checkbox"
            aria-label={`Seleccionar ${product.nombre}`}
            checked={selected}
            onChange={onToggle}
          />
        )}
      </td>
      <td className="cell-key" data-label="Código">
        {product.codigo}
      </td>
      <td className="cell-name" data-label="Nombre">
        <div className="name-with-badge">
          <span>{product.nombre}</span>
          {product.es_propio && <OwnBadge />}
        </div>
      </td>
      <td className="cell-company" data-label="Empresa">
        {product.empresa_detalle.nombre}
      </td>
      <td data-label="Características">
        <span className="text-clamped" title={product.caracteristicas}>
          {product.caracteristicas}
        </span>
      </td>
      <td data-label="Precios">
        <div className="price-list">
          <PriceList prices={product.precios} />
        </div>
      </td>
      <td className="cell-name cell-number" data-label="Cantidad">
        {product.cantidad}
      </td>
      <td className="cell-actions">
        <div className="action-buttons row-actions">
          <button
            onClick={onMovements}
            className="btn btn-outline btn-sm"
            aria-label={`Movimientos de ${product.nombre}`}
          >
            <History size={14} />
            <span>Movimientos</span>
          </button>
          {product.puede_editar && <RowActions editable onEdit={onEdit} onDelete={onDelete} />}
        </div>
      </td>
    </tr>
  );
}

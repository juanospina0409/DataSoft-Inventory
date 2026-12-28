import { Edit2, Trash2 } from 'lucide-react';

export default function RowActions({ editable, onEdit, onDelete }) {
  if (!editable) return <span className="read-only">Solo lectura</span>;

  return (
    <div className="action-buttons row-actions">
      <button onClick={onEdit} className="btn btn-outline btn-sm" title="Editar">
        <Edit2 size={14} />
      </button>
      <button onClick={onDelete} className="btn btn-danger btn-sm" title="Eliminar">
        <Trash2 size={14} />
      </button>
    </div>
  );
}

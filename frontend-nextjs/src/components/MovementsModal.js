import { useState } from 'react';
import { django } from '../lib/api';
import { movementLoader } from '../lib/loaders';
import { useLoader } from '../lib/useLoader';
import Field from './Field';
import Modal from './Modal';
import MovementHistory from './MovementHistory';

const TYPES = [
  { value: 'entrada', label: 'Entrada', quantityLabel: 'Unidades que entran' },
  { value: 'salida', label: 'Salida', quantityLabel: 'Unidades que salen' },
  { value: 'ajuste', label: 'Ajuste', quantityLabel: 'Unidades contadas' },
];
const EMPTY = { tipo: 'entrada', cantidad: '', motivo: '' };

/** Stock history of a product and, for those who can edit it, a form to add a movement. */
export default function MovementsModal({ product, onClose, onChanged }) {
  const history = useLoader(movementLoader(product.id), []);
  const [data, setData] = useState(EMPTY);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  const stock = history.data[0]?.saldo ?? product.cantidad;
  const isAdjustment = data.tipo === 'ajuste';
  const { quantityLabel } = TYPES.find(({ value }) => value === data.tipo);

  const field = (name) => ({
    id: name,
    name,
    value: data[name],
    onChange: (event) => setData({ ...data, [name]: event.target.value }),
  });

  const save = async () => {
    setSaving(true);
    setError('');
    try {
      await django(`/api/productos/${product.id}/movimientos/`, {
        method: 'POST',
        body: { ...data, cantidad: Number(data.cantidad) },
      });
      setData({ ...EMPTY, tipo: data.tipo });
    } catch (err) {
      setError(err.message);
    }
    // Also after a failure: if the connection was lost, the movement may have been saved, and
    // seeing it in the history prevents registering it twice
    await Promise.all([history.reload(), onChanged()]);
    setSaving(false);
  };

  return (
    <Modal
      title={`Movimientos de ${product.nombre}`}
      submitLabel={saving ? 'Registrando...' : 'Registrar Movimiento'}
      closeLabel="Cerrar"
      busy={saving}
      error={error || history.error}
      maxWidth="760px"
      onSubmit={product.puede_editar ? save : undefined}
      onClose={onClose}
    >
      <p className="movement-stock">
        Stock actual: <strong>{stock}</strong>
      </p>

      {product.puede_editar && (
        <div className="movement-fields">
          <div className="form-group">
            <label className="form-label" htmlFor="tipo">
              Tipo
            </label>
            <select className="form-control" {...field('tipo')}>
              {TYPES.map(({ value, label }) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </div>
          <Field
            label={quantityLabel}
            type="number"
            min={isAdjustment ? '0' : '1'}
            step="1"
            required
            {...field('cantidad')}
          />
          <Field
            label={isAdjustment ? 'Motivo' : 'Motivo (opcional)'}
            maxLength={200}
            placeholder={isAdjustment ? 'Ej: Conteo físico' : 'Ej: Compra a proveedor'}
            required={isAdjustment}
            {...field('motivo')}
          />
        </div>
      )}

      <MovementHistory movements={history.data} loading={history.loading} />
    </Modal>
  );
}

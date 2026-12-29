import { useState } from 'react';
import { Sparkles } from 'lucide-react';
import Field from './Field';
import Modal from './Modal';
import { django, fastapi } from '../lib/api';
import { CURRENCIES, validPrices } from '../lib/prices';

const MAX_DESCRIPTION_LENGTH = 5000;

/** Creates a product, or edits the one received. */
export default function ProductForm({ product, companies, onClose, onSaved }) {
  const [data, setData] = useState({
    codigo: product?.codigo ?? '',
    nombre: product?.nombre ?? '',
    caracteristicas: product?.caracteristicas ?? '',
    empresa: product?.empresa ?? companies[0]?.nit ?? '',
    // Only when creating: later on, the stock changes with movements
    ...(!product && { cantidad: 0 }),
  });
  // As written by the user: an empty field is not the same as a price of zero
  const [prices, setPrices] = useState(() => validPrices(product?.precios));
  const [error, setError] = useState('');
  const [suggesting, setSuggesting] = useState(false);

  const field = (name) => ({
    id: name,
    name,
    value: data[name],
    onChange: (event) => setData({ ...data, [name]: event.target.value }),
  });

  const suggestDescription = async () => {
    if (!data.nombre) {
      setError('Escribe el nombre del producto primero para guiar al asistente de IA');
      return;
    }
    setSuggesting(true);
    setError('');
    try {
      const { suggested } = await fastapi('/api/micro/ai/suggest', {
        method: 'POST',
        body: {
          nombre: data.nombre,
          caracteristicas: data.caracteristicas || 'Ninguna característica especificada',
        },
      });
      setData((previous) => ({ ...previous, caracteristicas: suggested }));
    } catch (err) {
      setError(err.message);
    } finally {
      setSuggesting(false);
    }
  };

  const save = async () => {
    setError('');
    const precios = Object.fromEntries(
      Object.entries(prices)
        .filter(([, price]) => price !== '')
        .map(([currency, price]) => [currency, Number(price)])
    );
    try {
      await django(product ? `/api/productos/${product.id}/` : '/api/productos/', {
        method: product ? 'PUT' : 'POST',
        body: { ...data, ...(!product && { cantidad: Number(data.cantidad) }), precios },
      });
      onSaved();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <Modal
      title={product ? 'Editar Producto' : 'Registrar Nuevo Producto'}
      submitLabel={product ? 'Guardar Cambios' : 'Registrar'}
      error={error}
      maxWidth="600px"
      onSubmit={save}
      onClose={onClose}
    >
      <div className="form-row">
        <Field label="Código Único" placeholder="Ej: PROD-001" required {...field('codigo')} />
        <Field
          label="Nombre del Producto"
          placeholder="Ej: Laptop Gamer X"
          required
          {...field('nombre')}
        />
      </div>

      <div className="form-group">
        <label className="form-label" htmlFor="empresa">
          Empresa Propietaria
        </label>
        <select className="form-control" required {...field('empresa')}>
          <option value="" disabled>
            Seleccione una empresa
          </option>
          {companies.map((company) => (
            <option key={company.nit} value={company.nit}>
              {company.nombre} (NIT: {company.nit})
            </option>
          ))}
        </select>
      </div>

      <div className="form-group">
        <div className="form-label-row">
          <label className="form-label" htmlFor="caracteristicas">
            Características
          </label>
          <button
            type="button"
            onClick={suggestDescription}
            className="btn btn-outline btn-tinted"
            disabled={suggesting}
          >
            <Sparkles size={12} />
            <span>{suggesting ? 'Generando...' : 'Optimizar con IA'}</span>
          </button>
        </div>
        <textarea
          className="form-control"
          placeholder="Ej: Memoria RAM de 16GB, Procesador Intel i7..."
          maxLength={MAX_DESCRIPTION_LENGTH}
          required
          {...field('caracteristicas')}
        />
      </div>

      <label className="form-label">Precios por Moneda (Mínimo uno)</label>
      <div className="form-row form-group-last">
        {CURRENCIES.map(({ code, symbol, step }) => (
          <Field
            key={code}
            id={`precio${code}`}
            label={`Precio en ${code} (${symbol})`}
            small
            type="number"
            min="0"
            step={step}
            placeholder={step ? '0.00' : '0'}
            value={prices[code] ?? ''}
            onChange={(event) => setPrices({ ...prices, [code]: event.target.value })}
          />
        ))}
        {product ? (
          <p className="form-hint">
            La cantidad se cambia desde el botón Movimientos del producto, para que quede en su
            historial.
          </p>
        ) : (
          <Field
            label="Cantidad Inicial"
            small
            type="number"
            min="0"
            placeholder="0"
            {...field('cantidad')}
          />
        )}
      </div>
    </Modal>
  );
}

import { useState } from 'react';
import Field from './Field';
import Modal from './Modal';
import { django } from '../lib/api';

const EMPTY = { nit: '', nombre: '', direccion: '', telefono: '' };

/** Creates a company, or edits the one received. */
export default function CompanyForm({ company, onClose, onSaved }) {
  const [data, setData] = useState(company ?? EMPTY);
  const [error, setError] = useState('');

  const field = (name) => ({
    id: name,
    value: data[name],
    onChange: (event) => setData({ ...data, [name]: event.target.value }),
    required: true,
  });

  const save = async () => {
    setError('');
    const { nit, nombre, direccion, telefono } = data;
    const path = company ? `/api/empresas/${encodeURIComponent(nit)}/` : '/api/empresas/';
    try {
      await django(path, {
        method: company ? 'PUT' : 'POST',
        body: { nit, nombre, direccion, telefono },
      });
      onSaved();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <Modal
      title={company ? 'Editar Empresa' : 'Registrar Nueva Empresa'}
      submitLabel={company ? 'Guardar Cambios' : 'Registrar'}
      error={error}
      onSubmit={save}
      onClose={onClose}
    >
      <Field
        label="NIT (Identificador Único)"
        placeholder="Ej: 900.123.456-1"
        disabled={Boolean(company)}
        {...field('nit')}
      />
      <Field
        label="Nombre de la Empresa"
        placeholder="Ej: DataSoft Inventory S.A.S."
        {...field('nombre')}
      />
      <Field label="Dirección" placeholder="Ej: Calle 100 # 15-20" {...field('direccion')} />
      <Field
        label="Teléfono"
        placeholder="Ej: +57 300 123 4567"
        className="form-group-last"
        {...field('telefono')}
      />
    </Modal>
  );
}

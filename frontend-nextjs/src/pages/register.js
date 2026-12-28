import { useState } from 'react';
import { Lock, LogIn, Mail, UserPlus } from 'lucide-react';
import Alert from '../components/Alert';
import AuthCard from '../components/AuthCard';
import Field from '../components/Field';
import { django } from '../lib/api';

const EMPTY = { correo: '', rol: 'Externo', password: '', confirmPassword: '' };

export default function Register() {
  const [data, setData] = useState(EMPTY);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [loading, setLoading] = useState(false);

  const field = (name) => ({
    id: name,
    value: data[name],
    onChange: (event) => setData({ ...data, [name]: event.target.value }),
    required: true,
  });

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError('');
    setSuccess('');

    const { confirmPassword, ...account } = data;
    if (account.password !== confirmPassword) {
      setError('Las contraseñas no coinciden');
      return;
    }

    setLoading(true);
    try {
      await django('/api/auth/register/', { method: 'POST', body: account });
      setSuccess('Usuario registrado correctamente. Ahora puedes iniciar sesión.');
      setData(EMPTY);
    } catch (err) {
      setError(
        err.status === 429
          ? 'Se crearon demasiadas cuentas desde esta red. Vuelve a intentarlo mañana.'
          : err.message
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthCard
      pageTitle="Crear cuenta"
      title="Crear cuenta"
      subtitle="Prueba DataSoft Inventory con tu propia cuenta"
      question="¿Ya tienes una cuenta?"
      link={{ href: '/login', label: 'Iniciar sesión', icon: LogIn }}
    >
      <Alert>{error}</Alert>
      <Alert type="success">{success}</Alert>

      <form onSubmit={handleSubmit}>
        <Field
          label="Correo Electrónico"
          icon={Mail}
          type="email"
          placeholder="ejemplo@correo.com"
          {...field('correo')}
        />

        <div className="form-group">
          <label className="form-label" htmlFor="rol">
            Rol
          </label>
          <select className="form-control" {...field('rol')}>
            <option value="Externo">Externo</option>
            <option value="Administrador">Administrador</option>
          </select>
          <p className="form-hint">
            {data.rol === 'Administrador'
              ? 'Podrás registrar empresas y productos, y editar o eliminar los que crees tú.'
              : 'Podrás consultar el inventario, sin modificarlo.'}
          </p>
        </div>

        <Field
          label="Contraseña"
          icon={Lock}
          type="password"
          placeholder="Mínimo 8 caracteres"
          minLength={8}
          {...field('password')}
        />
        <Field
          label="Confirmar contraseña"
          icon={Lock}
          type="password"
          placeholder="Repite tu contraseña"
          minLength={8}
          className="form-group-last"
          {...field('confirmPassword')}
        />

        <button type="submit" className="btn btn-primary" disabled={loading}>
          {!loading && <UserPlus size={18} />}
          <span>{loading ? 'Registrando...' : 'Crear cuenta'}</span>
        </button>
      </form>
    </AuthCard>
  );
}

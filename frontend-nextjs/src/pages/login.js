import { useState } from 'react';
import { useRouter } from 'next/router';
import { Eye, EyeOff, Lock, LogIn, Mail, UserPlus } from 'lucide-react';
import Alert from '../components/Alert';
import AuthCard from '../components/AuthCard';
import Field from '../components/Field';
import { django } from '../lib/api';
import { startSession } from '../lib/session';

export default function Login() {
  const router = useRouter();
  const [correo, setCorreo] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const toggleLabel = showPassword ? 'Ocultar contraseña' : 'Mostrar contraseña';

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError('');
    setLoading(true);
    try {
      startSession(
        await django('/api/auth/login/', { method: 'POST', body: { correo, password } })
      );
      router.push('/');
    } catch (err) {
      setError(
        err.status === 429
          ? 'Demasiados intentos. Espera un momento y vuelve a intentarlo.'
          : err.message
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthCard
      pageTitle="Iniciar Sesión"
      title="Bienvenido"
      subtitle="Ingresa tus credenciales para continuar"
      question="¿No tienes una cuenta?"
      link={{ href: '/register', label: 'Crear cuenta', icon: UserPlus }}
    >
      <Alert>{error}</Alert>

      <form onSubmit={handleSubmit}>
        <Field
          id="correo"
          label="Correo Electrónico"
          icon={Mail}
          type="email"
          placeholder="ejemplo@correo.com"
          value={correo}
          onChange={(event) => setCorreo(event.target.value)}
          required
        />
        <Field
          id="password"
          label="Contraseña"
          icon={Lock}
          type={showPassword ? 'text' : 'password'}
          placeholder="••••••••"
          className="form-group-last"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          required
          action={
            <button
              type="button"
              className="input-action"
              onClick={() => setShowPassword((visible) => !visible)}
              aria-label={toggleLabel}
              title={toggleLabel}
            >
              {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
            </button>
          }
        />

        <button type="submit" className="btn btn-primary" disabled={loading}>
          {!loading && <LogIn size={18} />}
          <span>{loading ? 'Ingresando...' : 'Ingresar'}</span>
        </button>
      </form>
    </AuthCard>
  );
}

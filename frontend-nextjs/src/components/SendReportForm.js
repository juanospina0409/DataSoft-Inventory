import { useState } from 'react';
import { Mail, Send } from 'lucide-react';
import Alert from './Alert';
import { fastapi } from '../lib/api';

export default function SendReportForm({ disabled }) {
  const [email, setEmail] = useState('');
  const [sending, setSending] = useState(false);
  const [status, setStatus] = useState(null); // { type, message }

  const handleSubmit = async (event) => {
    event.preventDefault();
    setSending(true);
    setStatus(null);
    try {
      const { message } = await fastapi('/api/micro/email/send-pdf', {
        method: 'POST',
        body: { email },
      });
      setStatus({ type: 'success', message });
      setEmail('');
    } catch (err) {
      setStatus({ type: 'danger', message: err.message });
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="report-card">
      <h3>
        <Mail size={18} />
        <span>Enviar Reporte por Correo Electrónico</span>
      </h3>
      <p>
        Ingresa un correo electrónico y el microservicio generará el PDF actual y lo enviará vía la
        API de Brevo.
      </p>

      <Alert type={status?.type} compact>
        {status?.message}
      </Alert>

      <form onSubmit={handleSubmit} className="report-form">
        <input
          type="email"
          className="form-control"
          aria-label="Correo de destino"
          placeholder="correo-destino@ejemplo.com"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          required
          disabled={disabled || sending}
        />
        <button type="submit" className="btn btn-primary btn-auto" disabled={disabled || sending}>
          <Send size={16} />
          <span>{sending ? 'Enviando...' : 'Enviar Reporte'}</span>
        </button>
      </form>
    </div>
  );
}

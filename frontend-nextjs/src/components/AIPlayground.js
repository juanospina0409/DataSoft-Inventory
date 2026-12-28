import { useState } from 'react';
import { Cpu, Sparkles } from 'lucide-react';
import Alert from './Alert';
import Field from './Field';
import { fastapi } from '../lib/api';

export default function AIPlayground() {
  const [name, setName] = useState('');
  const [features, setFeatures] = useState('');
  const [result, setResult] = useState(null); // { suggested, restantes }
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (event) => {
    event.preventDefault();
    setLoading(true);
    setResult(null);
    setError('');
    try {
      setResult(
        await fastapi('/api/micro/ai/suggest', {
          method: 'POST',
          body: { nombre: name, caracteristicas: features || 'Sin especificar' },
        })
      );
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="glow-card ai-playground">
      <h2 className="section-title">
        <Sparkles size={20} style={{ color: 'var(--primary)' }} />
        <span>Asistente Copiloto de IA</span>
      </h2>
      <p className="section-text">
        Esta herramienta utiliza un modelo de Lenguaje de Inteligencia Artificial para optimizar
        descripciones. Está integrado en el botón <strong>Optimizar con IA</strong> del formulario
        de registro de productos, pero puedes probarlo de manera independiente en este laboratorio:
      </p>

      <form onSubmit={handleSubmit} className="ai-form">
        <Field
          id="aiName"
          label="Nombre de Producto Ejemplo"
          placeholder="Ej: Teclado Mecánico RGB Pro"
          value={name}
          onChange={(event) => setName(event.target.value)}
          required
        />
        <div className="form-group">
          <label className="form-label" htmlFor="aiFeatures">
            Características en bruto
          </label>
          <textarea
            id="aiFeatures"
            className="form-control"
            placeholder="Ej: switches cherry brown, bateria recargable, Bluetooth 5.1"
            value={features}
            onChange={(event) => setFeatures(event.target.value)}
          />
        </div>
        <button type="submit" className="btn btn-primary btn-auto" disabled={loading}>
          <Cpu size={16} />
          <span>{loading ? 'Procesando con IA...' : 'Generar Sugerencia'}</span>
        </button>
      </form>

      <Alert>{error}</Alert>

      {result && (
        <div className="ai-result">
          <h4>Descripción sugerida por la IA:</h4>
          <p>{result.suggested}</p>
          <p className="ai-remaining">Sugerencias restantes hoy: {result.restantes}</p>
        </div>
      )}
    </div>
  );
}

import { X } from 'lucide-react';
import Alert from './Alert';

/** Form in a window. `error` is shown above the fields. */
export default function Modal({
  title,
  submitLabel,
  error,
  maxWidth,
  onSubmit,
  onClose,
  children,
}) {
  const handleSubmit = (event) => {
    event.preventDefault();
    onSubmit();
  };

  return (
    <div className="modal-overlay">
      <div
        className="modal-content"
        style={{ maxWidth }}
        role="dialog"
        aria-modal="true"
        aria-label={title}
      >
        <div className="modal-header">
          <h3 className="modal-title">{title}</h3>
          <button onClick={onClose} className="modal-close" aria-label="Cerrar">
            <X size={20} />
          </button>
        </div>

        <Alert compact>{error}</Alert>

        <form onSubmit={handleSubmit}>
          {children}
          <div className="modal-actions">
            <button type="button" onClick={onClose} className="btn btn-outline">
              Cancelar
            </button>
            <button type="submit" className="btn btn-primary">
              {submitLabel}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

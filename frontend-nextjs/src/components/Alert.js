import { AlertCircle, CheckCircle2 } from 'lucide-react';

/** What only matters to whoever is going to fix it. */
function ErrorDetails({ error }) {
  // An error of the user, such as a repeated code, is already explained in its message
  const isFailure = error.status >= 500 && error.requestId;
  return (
    <>
      {error.cause && <small>Causa: {error.cause}</small>}
      {isFailure && (
        <small>
          Código: {error.code} · Referencia: {error.requestId}
        </small>
      )}
    </>
  );
}

/** Its content is a text or an error. */
export default function Alert({ type = 'danger', compact = false, children }) {
  if (!children) return null;

  const Icon = type === 'success' ? CheckCircle2 : AlertCircle;
  const isError = children instanceof Error;
  return (
    <div className={`alert alert-${type} ${compact ? 'alert-compact' : ''}`} role="alert">
      <Icon size={compact ? 16 : 18} />
      <span>
        {isError ? children.message : children}
        {isError && <ErrorDetails error={children} />}
      </span>
    </div>
  );
}

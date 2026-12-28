import { AlertCircle, CheckCircle2 } from 'lucide-react';

export default function Alert({ type = 'danger', compact = false, children }) {
  if (!children) return null;

  const Icon = type === 'success' ? CheckCircle2 : AlertCircle;
  return (
    <div className={`alert alert-${type} ${compact ? 'alert-compact' : ''}`}>
      <Icon size={compact ? 16 : 18} />
      <span>{children}</span>
    </div>
  );
}

export function Loading({ children }) {
  return <div className="loading">{children}</div>;
}

export function EmptyState({ icon: Icon, hint, children }) {
  return (
    <div className="empty-state">
      <Icon size={48} strokeWidth={1} className="empty-state-icon" />
      <p>{children}</p>
      {hint && <p className="empty-state-hint">{hint}</p>}
    </div>
  );
}

/** Label and input. With `icon`, it goes inside the input; `action` adds a button at the end. */
export default function Field({ id, label, icon: Icon, action, small, className = '', ...input }) {
  const control = (
    <input
      id={id}
      name={id}
      type="text"
      className={`form-control ${Icon ? 'has-icon' : ''} ${action ? 'has-action' : ''}`}
      {...input}
    />
  );

  return (
    <div className={`form-group ${className}`}>
      <label className={`form-label ${small ? 'form-label-sm' : ''}`} htmlFor={id}>
        {label}
      </label>
      {Icon ? (
        <div className="input-with-icon">
          <Icon size={16} className="input-icon" />
          {control}
          {action}
        </div>
      ) : (
        control
      )}
    </div>
  );
}

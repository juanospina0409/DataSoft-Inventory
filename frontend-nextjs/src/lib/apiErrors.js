/** Turns an error response from Django into a message: general (`detail`) or by field. */
export function apiErrorMessage(data, fallback) {
  if (typeof data?.detail === 'string') return data.detail;

  const messages = Object.entries(data ?? {}).flatMap(([field, errors]) =>
    [errors]
      .flat()
      .filter((error) => typeof error === 'string')
      .map((error) =>
        field === 'non_field_errors'
          ? error
          : `${field.charAt(0).toUpperCase()}${field.slice(1)}: ${error}`
      )
  );
  return messages.join(' ') || fallback;
}

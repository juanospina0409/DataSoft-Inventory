export const CURRENCIES = [
  { code: 'USD', symbol: '$', step: '0.01' },
  { code: 'COP', symbol: '$' },
  { code: 'EUR', symbol: '€', step: '0.01' },
];

/** Keeps only the prices that can be displayed, so one invalid record cannot break the page. */
export function validPrices(prices) {
  return Object.fromEntries(
    Object.entries(prices ?? {}).filter(([, value]) => Number.isFinite(value))
  );
}

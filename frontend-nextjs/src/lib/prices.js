/** Keeps only the prices that can be displayed, so one invalid record cannot break the page. */
export function validPrices(prices) {
  return Object.fromEntries(
    Object.entries(prices ?? {}).filter(([, value]) => Number.isFinite(value))
  );
}

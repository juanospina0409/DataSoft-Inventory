import { validPrices } from '../lib/prices';

export default function PriceList({ prices }) {
  const entries = Object.entries(validPrices(prices));
  if (entries.length === 0) return '—';

  return entries.map(([currency, value]) => (
    <span key={currency} className="price-badge">
      {currency === 'EUR' ? '€' : '$'} {value.toLocaleString()} {currency}
    </span>
  ));
}

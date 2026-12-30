import { django } from './api';

// Shared by several pages: the cache recognizes the data by its function
export const loadCompanies = () => django('/api/empresas/');
export const loadProducts = () => django('/api/productos/');

const movementLoaders = new Map(); // product ID -> its load function

/** Always the same function for each product, because the cache recognizes the data by it. */
export function movementLoader(productId) {
  if (!movementLoaders.has(productId)) {
    movementLoaders.set(productId, () => django(`/api/productos/${productId}/movimientos/`));
  }
  return movementLoaders.get(productId);
}

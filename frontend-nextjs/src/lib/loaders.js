import { django } from './api';

// Shared by several pages: the cache recognizes the data by its function
export const loadCompanies = () => django('/api/empresas/');
export const loadProducts = () => django('/api/productos/');

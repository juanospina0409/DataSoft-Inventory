import { useState } from 'react';
import Head from 'next/head';
import { Box, Plus, Trash2 } from 'lucide-react';
import Alert from '../components/Alert';
import Layout from '../components/Layout';
import OwnBadge from '../components/OwnBadge';
import { EmptyState, Loading } from '../components/Placeholders';
import PriceList from '../components/PriceList';
import ProductForm from '../components/ProductForm';
import RowActions from '../components/RowActions';
import { django } from '../lib/api';
import { loadCompanies, loadProducts } from '../lib/loaders';
import { useUser } from '../lib/session';
import { useLoader } from '../lib/useLoader';

export default function Productos() {
  const { isAdmin } = useUser();
  const { data: products, loading, error, reload } = useLoader(loadProducts, []);
  // Only the form uses them, and only administrators can open it
  const companyList = useLoader(isAdmin ? loadCompanies : null, []);
  const companies = companyList.data;
  const [form, setForm] = useState(null); // { product } while the window is open
  const [selectedIds, setSelectedIds] = useState([]);

  // Only the products that the user can delete can be selected
  const editableIds = products.filter((product) => product.puede_editar).map(({ id }) => id);

  const toggle = (id) =>
    setSelectedIds((ids) =>
      ids.includes(id) ? ids.filter((other) => other !== id) : [...ids, id]
    );

  const toggleAll = () =>
    setSelectedIds(selectedIds.length === editableIds.length ? [] : editableIds);

  const openCreateForm = () => {
    if (companies.length === 0) alert('Registra una empresa primero para asociarle el producto.');
    else setForm({});
  };

  const handleSaved = () => {
    setForm(null);
    reload();
  };

  const deleteProducts = async (ids, question) => {
    if (!confirm(question)) return;

    const failures = [];
    for (const id of ids) {
      try {
        await django(`/api/productos/${id}/`, { method: 'DELETE' });
      } catch (err) {
        failures.push(err.message);
      }
    }
    if (failures.length > 0) {
      alert(`No se pudieron eliminar ${failures.length} de ${ids.length}: ${failures[0]}`);
    }
    setSelectedIds((selected) => selected.filter((id) => !ids.includes(id)));
    reload();
  };

  const handleBulkDelete = () =>
    deleteProducts(
      selectedIds,
      selectedIds.length === 1
        ? '¿Está seguro de que desea eliminar el producto seleccionado?'
        : `¿Está seguro de que desea eliminar los ${selectedIds.length} productos seleccionados?`
    );

  return (
    <Layout>
      <Head>
        <title>Productos - DataSoft Inventory</title>
      </Head>

      <div className="page-header">
        <div>
          <h1 className="page-title">Productos</h1>
          <p className="page-subtitle">Visualización y gestión del catálogo global de productos</p>
        </div>
        {isAdmin && (
          <div className="page-actions">
            {selectedIds.length > 0 && (
              <button onClick={handleBulkDelete} className="btn btn-danger btn-auto">
                <Trash2 size={18} />
                <span>Eliminar Seleccionados ({selectedIds.length})</span>
              </button>
            )}
            <button
              onClick={openCreateForm}
              className="btn btn-primary btn-auto"
              disabled={companyList.loading}
            >
              <Plus size={18} />
              <span>Registrar Producto</span>
            </button>
          </div>
        )}
      </div>

      <Alert>{error || companyList.error}</Alert>

      {loading ? (
        <Loading>Cargando listado...</Loading>
      ) : products.length === 0 ? (
        <EmptyState
          icon={Box}
          hint={isAdmin && 'Utiliza el botón de arriba para registrar uno nuevo.'}
        >
          No hay productos registrados en el catálogo.
        </EmptyState>
      ) : (
        <div className="table-container">
          <div className="table-responsive">
            <table className="data-table">
              <thead>
                <tr>
                  <th className="cell-checkbox">
                    {editableIds.length > 0 && (
                      <input
                        type="checkbox"
                        aria-label="Seleccionar todos"
                        checked={selectedIds.length === editableIds.length}
                        onChange={toggleAll}
                      />
                    )}
                  </th>
                  <th>Código</th>
                  <th>Nombre</th>
                  <th>Empresa</th>
                  <th>Características</th>
                  <th>Precios</th>
                  <th>Cantidad</th>
                  {isAdmin && <th className="cell-right">Acciones</th>}
                </tr>
              </thead>
              <tbody>
                {products.map((product) => (
                  <tr key={product.id}>
                    <td>
                      {product.puede_editar && (
                        <input
                          type="checkbox"
                          aria-label={`Seleccionar ${product.nombre}`}
                          checked={selectedIds.includes(product.id)}
                          onChange={() => toggle(product.id)}
                        />
                      )}
                    </td>
                    <td className="cell-key">{product.codigo}</td>
                    <td className="cell-name">
                      {product.nombre}
                      {product.es_propio && <OwnBadge />}
                    </td>
                    <td className="cell-company">{product.empresa_detalle.nombre}</td>
                    <td className="cell-truncated" title={product.caracteristicas}>
                      {product.caracteristicas}
                    </td>
                    <td>
                      <PriceList prices={product.precios} />
                    </td>
                    <td className="cell-name">{product.cantidad}</td>
                    {isAdmin && (
                      <td className="cell-right">
                        <RowActions
                          editable={product.puede_editar}
                          onEdit={() => setForm({ product })}
                          onDelete={() =>
                            deleteProducts(
                              [product.id],
                              `¿Está seguro de que desea eliminar el producto ${product.nombre} (${product.codigo})?`
                            )
                          }
                        />
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {form && (
        <ProductForm
          product={form.product}
          companies={companies}
          onClose={() => setForm(null)}
          onSaved={handleSaved}
        />
      )}
    </Layout>
  );
}

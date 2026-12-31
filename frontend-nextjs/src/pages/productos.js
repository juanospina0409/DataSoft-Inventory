import { useState } from 'react';
import Head from 'next/head';
import { Box, Plus, Trash2 } from 'lucide-react';
import Alert from '../components/Alert';
import Layout from '../components/Layout';
import MovementsModal from '../components/MovementsModal';
import { EmptyState, Loading } from '../components/Placeholders';
import ProductForm from '../components/ProductForm';
import ProductRow from '../components/ProductRow';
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
  const [movementsOf, setMovementsOf] = useState(null); // Product whose history is open
  const [problem, setProblem] = useState(null); // Text or error of the last action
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
    const isMissingCompany = companies.length === 0;
    setProblem(isMissingCompany && 'Registra una empresa primero para asociarle el producto.');
    if (!isMissingCompany) setForm({});
  };

  const handleSaved = () => {
    setForm(null);
    reload();
  };

  const deleteProducts = async (ids, question) => {
    if (!confirm(question)) return;
    setProblem(null);

    const failures = [];
    for (const id of ids) {
      try {
        await django(`/api/productos/${id}/`, { method: 'DELETE' });
      } catch (err) {
        failures.push(err);
      }
    }
    if (failures.length > 0) {
      setProblem(
        ids.length === 1
          ? failures[0]
          : `No se pudieron eliminar ${failures.length} de ${ids.length}: ${failures[0].message}`
      );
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

      <Alert>{error || companyList.error || problem}</Alert>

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
        <div className="table-container table-cards">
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
                  <th className="cell-number">Cantidad</th>
                  <th className="cell-right">Acciones</th>
                </tr>
              </thead>
              <tbody>
                {products.map((product) => (
                  <ProductRow
                    key={product.id}
                    product={product}
                    selected={selectedIds.includes(product.id)}
                    onToggle={() => toggle(product.id)}
                    onMovements={() => setMovementsOf(product)}
                    onEdit={() => setForm({ product })}
                    onDelete={() =>
                      deleteProducts(
                        [product.id],
                        `¿Está seguro de que desea eliminar el producto ${product.nombre} (${product.codigo})?`
                      )
                    }
                  />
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
      {movementsOf && (
        <MovementsModal
          product={movementsOf}
          onClose={() => setMovementsOf(null)}
          onChanged={reload}
        />
      )}
    </Layout>
  );
}

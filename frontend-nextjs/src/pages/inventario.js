import { useState } from 'react';
import Head from 'next/head';
import { ClipboardList, Download, Search } from 'lucide-react';
import Alert from '../components/Alert';
import Layout from '../components/Layout';
import { EmptyState, Loading } from '../components/Placeholders';
import PriceList from '../components/PriceList';
import SendReportForm from '../components/SendReportForm';
import { fastapiFile } from '../lib/api';
import { loadProducts } from '../lib/loaders';
import { useLoader } from '../lib/useLoader';

function matches(product, term) {
  return [product.nombre, product.codigo, product.empresa_detalle.nombre].some((text) =>
    text.toLowerCase().includes(term.toLowerCase())
  );
}

function groupByCompany(products) {
  const groups = new Map();
  for (const product of products) {
    const company = product.empresa_detalle.nombre;
    groups.set(company, [...(groups.get(company) ?? []), product]);
  }
  return groups;
}

function saveFile(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export default function Inventario() {
  const { data: products, loading, error } = useLoader(loadProducts, []);
  const [searchTerm, setSearchTerm] = useState('');
  const [downloadError, setDownloadError] = useState(null);
  const [downloading, setDownloading] = useState(false);
  const isEmpty = products.length === 0;

  const groups = groupByCompany(products.filter((product) => matches(product, searchTerm)));

  const handleDownload = async () => {
    setDownloading(true);
    setDownloadError(null);
    try {
      const pdf = await fastapiFile('/api/micro/pdf/generate', { method: 'POST', body: {} });
      saveFile(pdf, `reporte_inventario_${new Date().toISOString().slice(0, 10)}.pdf`);
    } catch (err) {
      setDownloadError(err);
    } finally {
      setDownloading(false);
    }
  };

  return (
    <Layout>
      <Head>
        <title>Inventario Consolidado - DataSoft Inventory</title>
      </Head>

      <div className="page-header">
        <div>
          <h1 className="page-title">Inventario de Productos</h1>
          <p className="page-subtitle">
            Reporte consolidado de productos por empresa y exportación de datos
          </p>
        </div>
        <button
          onClick={handleDownload}
          className="btn btn-secondary btn-auto"
          disabled={isEmpty || downloading}
        >
          <Download size={18} />
          <span>{downloading ? 'Generando PDF...' : 'Descargar PDF'}</span>
        </button>
      </div>

      <Alert>{error || downloadError}</Alert>

      <SendReportForm disabled={isEmpty} />

      <div className="search-wrapper">
        <Search size={18} style={{ color: 'var(--text-muted)' }} />
        <input
          type="text"
          className="search-input"
          aria-label="Buscar en el inventario"
          placeholder="Buscar por producto, código o empresa..."
          value={searchTerm}
          onChange={(event) => setSearchTerm(event.target.value)}
          disabled={isEmpty}
        />
      </div>

      {loading ? (
        <Loading>Cargando inventario...</Loading>
      ) : isEmpty ? (
        <EmptyState icon={ClipboardList}>No hay inventario registrado en este momento.</EmptyState>
      ) : groups.size === 0 ? (
        <Loading>No se encontraron resultados para la búsqueda {searchTerm}.</Loading>
      ) : (
        [...groups].map(([company, companyProducts]) => (
          <section key={company} className="inventory-group">
            <h2>
              <span>{company}</span>
              <span className="inventory-group-count">
                ({companyProducts.length} {companyProducts.length === 1 ? 'producto' : 'productos'})
              </span>
            </h2>

            <div className="table-container">
              <div className="table-responsive">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th style={{ width: '150px' }}>Código</th>
                      <th style={{ width: '250px' }}>Nombre de Producto</th>
                      <th>Características</th>
                      <th style={{ width: '300px' }}>Precios</th>
                      <th style={{ width: '150px' }}>Cantidad</th>
                    </tr>
                  </thead>
                  <tbody>
                    {companyProducts.map((product) => (
                      <tr key={product.id}>
                        <td className="cell-key">{product.codigo}</td>
                        <td className="cell-name">{product.nombre}</td>
                        <td>{product.caracteristicas}</td>
                        <td>
                          <PriceList prices={product.precios} />
                        </td>
                        <td className="cell-name">{product.cantidad}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </section>
        ))
      )}
    </Layout>
  );
}

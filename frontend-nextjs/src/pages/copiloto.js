import Head from 'next/head';
import AIPlayground from '../components/AIPlayground';
import AuditLedger from '../components/AuditLedger';
import Layout from '../components/Layout';

export default function Copiloto() {
  return (
    <Layout>
      <Head>
        <title>IA y Auditoría Blockchain - DataSoft Inventory</title>
      </Head>

      <div className="page-header">
        <div>
          <h1 className="page-title">IA y Auditoría Blockchain</h1>
          <p className="page-subtitle">
            Funcionalidad integrada en el flujo del sistema para mejorar la experiencia del usuario
            y la seguridad de los datos.
          </p>
        </div>
      </div>

      <div className="copilot-section">
        <AIPlayground />
        <AuditLedger />
      </div>
    </Layout>
  );
}

import Head from 'next/head';
import Link from 'next/link';
import Layout from './Layout';

/** Frame shared by the login and the registration, with a link from one to the other. */
export default function AuthCard({ pageTitle, title, subtitle, question, link, children }) {
  const { href, label, icon: Icon } = link;

  return (
    <Layout>
      <Head>
        <title>{`${pageTitle} - DataSoft Inventory`}</title>
      </Head>
      <div className="auth-wrapper">
        <div className="auth-card">
          <h2 className="card-title">{title}</h2>
          <p className="card-subtitle">{subtitle}</p>
          {children}
          <p className="card-subtitle auth-switch">
            {question}
            <Link href={href} className="btn btn-outline btn-tinted">
              <Icon size={12} />
              <span>{label}</span>
            </Link>
          </p>
        </div>
      </div>
    </Layout>
  );
}

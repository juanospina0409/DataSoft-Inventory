import Link from 'next/link';
import { ArrowRight } from 'lucide-react';

export default function QuickAction({ href, title, children }) {
  return (
    <Link href={href} className="quick-action-card">
      <div>
        <h3>{title}</h3>
        <p>{children}</p>
      </div>
      <ArrowRight size={20} />
    </Link>
  );
}

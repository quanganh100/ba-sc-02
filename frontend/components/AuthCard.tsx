import Link from "next/link";
import { ReactNode } from "react";

export default function AuthCard({
  title,
  subtitle,
  children,
  footer,
}: {
  title: string;
  subtitle?: string;
  children: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <main className="min-h-screen flex items-center justify-center bg-cream px-4">
      <div className="w-full max-w-sm">
        <Link href="/" className="flex items-center gap-2 justify-center mb-8">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-maroon text-gold font-display font-semibold text-sm">
            A
          </div>
          <span className="font-display text-maroon text-sm">Tư vấn tuyển sinh ASU</span>
        </Link>

        <div className="rounded-2xl border border-neutral-200 bg-white p-6 shadow-sm">
          <h1 className="font-display text-xl text-maroon mb-1">{title}</h1>
          {subtitle && <p className="text-sm text-neutral-500 mb-5">{subtitle}</p>}
          {children}
        </div>

        {footer && <p className="text-center text-sm text-neutral-500 mt-4">{footer}</p>}
      </div>
    </main>
  );
}

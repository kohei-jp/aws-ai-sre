import Link from "next/link";
import type { ReactNode } from "react";

import "./globals.css";

// タブ名は画面ごとに <title> で付ける。ここの metadata で付けると、画面の側の名前が使われない。

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="ja">
      <body className="bg-slate-50 text-slate-900 antialiased">
        <header className="border-b border-slate-200 bg-white">
          <div className="mx-auto max-w-6xl px-4 py-3">
            <Link href="/incidents" className="font-semibold">
              AWS AI SRE
            </Link>
          </div>
        </header>
        <main className="mx-auto max-w-6xl px-4 py-6">{children}</main>
      </body>
    </html>
  );
}

import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "Phoenix Flow",
  description: "AI lead qualification and workflow automation",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>
        <aside>
          <div className="brand">
            PHOENIX <span>FLOW</span>
          </div>
          <nav>
            <Link href="/">Dashboard</Link>
            <Link href="/leads/new">Add lead</Link>
            <Link href="/leads">All leads</Link>
          </nav>
        </aside>
        <main>{children}</main>
      </body>
    </html>
  );
}

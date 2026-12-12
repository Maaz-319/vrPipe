import type { Metadata } from "next";
import { Instrument_Sans, JetBrains_Mono } from "next/font/google";
import Link from "next/link";
import { Suspense } from "react";

import { AppNavLinks } from "@/components/app-nav";
import { HealthBadge } from "@/components/health-badge";

import { Providers } from "./providers";
import "./globals.css";

const instrumentSans = Instrument_Sans({
  variable: "--font-instrument-sans",
  subsets: ["latin"],
  axes: ["wdth"],
});

const jetbrainsMono = JetBrains_Mono({
  variable: "--font-jetbrains-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "vrPipe",
  description: "Vulnerability report triage and verification",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${instrumentSans.variable} ${jetbrainsMono.variable} dark h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">
        <Providers>
          <header className="border-b">
            <nav className="mx-auto flex h-14 w-full max-w-6xl items-center gap-6 px-4">
              <Link href="/" className="font-semibold">
                vrPipe
              </Link>
              <Suspense fallback={null}>
                <AppNavLinks />
              </Suspense>
              <div className="ml-auto">
                <HealthBadge />
              </div>
            </nav>
          </header>
          <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6">{children}</main>
        </Providers>
      </body>
    </html>
  );
}

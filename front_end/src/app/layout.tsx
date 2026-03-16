/**
 * Root layout — wraps EVERY route (auth + platform) with global providers.
 * Language direction defaults to RTL/Arabic; AuthContext overrides it live.
 */
import type { Metadata } from "next";
import "./globals.css";
import Providers from "@/app/providers";

export const metadata: Metadata = {
  title: "الانس | منصة التشريعات الأردنية",
  description:
    "الانس: رفيقك الذكي في استكشاف التشريعات الأردنية — Al-Unss: Smart Companion for Jordanian Legislation.",
  icons: { icon: "/favicon.ico" },
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="ar" dir="rtl" suppressHydrationWarning>
      <head />
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}

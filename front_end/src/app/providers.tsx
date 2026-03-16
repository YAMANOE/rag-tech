"use client";

/**
 * providers.tsx — wraps the app in all React context providers.
 */

import { AuthProvider } from "@/contexts/AuthContext";

export default function Providers({ children }: { children: React.ReactNode }) {
  return <AuthProvider>{children}</AuthProvider>;
}

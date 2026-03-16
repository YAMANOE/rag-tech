/**
 * Platform route group layout — wraps all protected pages with PlatformLayout.
 * <Providers> is NOT duplicated here; it lives in the root layout instead.
 */
import PlatformLayout  from "@/components/layout/PlatformLayout";

export default function PlatformGroupLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return <PlatformLayout>{children}</PlatformLayout>;
}

import { redirect } from "next/navigation";

/** Root "/" redirects to the Legislation page (or login via ProtectedRoute). */
export default function HomePage() {
  redirect("/legislation");
}

"use client";

import ProtectedRoute from "@/components/auth/ProtectedRoute";
import { useAuth } from "@/contexts/AuthContext";

export default function ProfilePage() {
  const { user } = useAuth();
  const isRtl = user?.preferredLang === "ar";

  return (
    <ProtectedRoute>
      <div className="space-y-6">
        <div className="page-heading">
          <div>
            <h1 className="page-title">{isRtl ? "الملف الشخصي" : "My Profile"}</h1>
            <p className="page-subtitle">
              {isRtl ? "عرض بيانات الحساب والدور والصلاحيات" : "View account details, role, and permissions"}
            </p>
          </div>
        </div>

        <section className="rounded-xl border border-border bg-surface p-6 shadow-sm">
          <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <dt className="text-xs text-slate-500">{isRtl ? "الاسم الكامل" : "Full Name"}</dt>
              <dd className="mt-1 text-sm font-medium text-slate-800">{user?.fullName ?? "-"}</dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">{isRtl ? "البريد الإلكتروني" : "Email"}</dt>
              <dd className="mt-1 text-sm font-medium text-slate-800" dir="ltr">{user?.email ?? "-"}</dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">{isRtl ? "المعرّف" : "User ID"}</dt>
              <dd className="mt-1 break-all text-sm font-medium text-slate-800">{user?.userId ?? "-"}</dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">{isRtl ? "اللغة" : "Language"}</dt>
              <dd className="mt-1 text-sm font-medium text-slate-800">{user?.preferredLang === "ar" ? "العربية" : "English"}</dd>
            </div>
          </dl>
        </section>

        <section className="rounded-xl border border-border bg-surface p-6 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-800">{isRtl ? "الأدوار" : "Roles"}</h2>
          <div className="mt-3 flex flex-wrap gap-2">
            {(user?.roles ?? []).map((role) => (
              <span key={role} className="rounded-full bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-700">
                {role}
              </span>
            ))}
          </div>
        </section>

        <section className="rounded-xl border border-border bg-surface p-6 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-800">{isRtl ? "الصلاحيات" : "Permissions"}</h2>
          <ul className="mt-3 space-y-2 text-sm text-slate-700">
            {(user?.permissions ?? []).map((permission) => (
              <li key={permission} className="rounded-md bg-surface-subtle px-3 py-2" dir="ltr">
                {permission}
              </li>
            ))}
          </ul>
        </section>
      </div>
    </ProtectedRoute>
  );
}

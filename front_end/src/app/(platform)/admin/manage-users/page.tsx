"use client";

import { useEffect, useMemo, useState } from "react";
import { UserPlus, CheckCircle2, X, ShieldOff, ArrowRight, Trash2 } from "lucide-react";
import { useRouter } from "next/navigation";

import ProtectedRoute from "@/components/auth/ProtectedRoute";
import { useAuth } from "@/contexts/AuthContext";
import { api } from "@/lib/api";
import type { Role } from "@/types/auth";

type AdminRow = {
  id: string;
  fullName: string;
  email: string;
  role: Role;
  createdAt: string;
  isActive: boolean;
};

const ROLE_LABELS: Record<Role, { ar: string; cls: string }> = {
  super_admin: { ar: "مسؤول نظام خارق", cls: "bg-indigo-100 text-indigo-800" },
  admin: { ar: "مسؤول نظام", cls: "bg-blue-100 text-blue-800" },
  viewer: { ar: "مشاهد / محلل", cls: "bg-slate-100 text-slate-600" },
};

function AccessDenied() {
  const router = useRouter();
  return (
    <div className="flex min-h-[65vh] flex-col items-center justify-center gap-5 px-4 text-center">
      <div className="rounded-full bg-red-50 p-5">
        <ShieldOff className="h-12 w-12 text-red-500" aria-hidden="true" />
      </div>
      <div>
        <h2 className="text-xl font-bold text-slate-800">403 — وصول مرفوض · Access Denied</h2>
        <p className="mt-1 text-sm text-slate-500">هذه الصفحة مخصصة لمسؤول النظام الخارق فقط.</p>
      </div>
      <button onClick={() => router.back()} className="btn-secondary inline-flex items-center gap-2">
        <ArrowRight className="h-4 w-4" aria-hidden="true" />
        العودة · Go back
      </button>
    </div>
  );
}

export default function ManageUsersPage() {
  return (
    <ProtectedRoute requiredPermissions={["admin.users.write"]} fallback={<AccessDenied />}>
      <ManageUsersContent />
    </ProtectedRoute>
  );
}

function ManageUsersContent() {
  const { user } = useAuth();
  const isRtl = user?.preferredLang === "ar";

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<"admin" | "viewer">("admin");
  const [loading, setLoading] = useState(false);

  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState<"all" | Role>("all");
  const [statusFilter, setStatusFilter] = useState<"all" | "active" | "inactive">("all");

  const [tableLoading, setTableLoading] = useState(true);
  const [toast, setToast] = useState<string | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [roster, setRoster] = useState<AdminRow[]>([]);

  const refreshUsers = async () => {
    const { data } = await api.adminUsers.list();
    const rows = (data.users ?? []) as Array<{
      userId: string;
      fullName: string;
      email: string;
      roles: string[];
      createdAt: string;
      isActive: boolean;
    }>;

    setRoster(
      rows.map((row) => ({
        id: row.userId,
        fullName: row.fullName,
        email: row.email,
        role: row.roles.includes("super_admin")
          ? "super_admin"
          : row.roles.includes("admin")
            ? "admin"
            : "viewer",
        createdAt: row.createdAt.slice(0, 10),
        isActive: row.isActive,
      })),
    );
  };

  useEffect(() => {
    const loadUsers = async () => {
      try {
        await refreshUsers();
      } finally {
        setTableLoading(false);
      }
    };

    loadUsers();
  }, []);

  const validate = () => {
    const e: Record<string, string> = {};
    if (!fullName.trim()) e.fullName = isRtl ? "الاسم مطلوب." : "Full name is required.";
    if (!email.trim() || !email.includes("@")) e.email = isRtl ? "بريد إلكتروني صحيح مطلوب." : "Valid email required.";
    if (password.length < 8) e.password = isRtl ? "كلمة المرور 8 أحرف على الأقل." : "Password must be at least 8 characters.";
    if (roster.some((r) => r.email === email.trim().toLowerCase())) {
      e.email = isRtl ? "هذا البريد مسجّل مسبقاً." : "Email already registered.";
    }
    return e;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const errs = validate();
    if (Object.keys(errs).length) {
      setErrors(errs);
      return;
    }

    setErrors({});
    setLoading(true);

    try {
      await api.adminUsers.create({
        fullName: fullName.trim(),
        email: email.trim().toLowerCase(),
        password,
        role,
      });

      await refreshUsers();
      setFullName("");
      setEmail("");
      setPassword("");
      setRole("admin");
      setToast(isRtl ? "تم إنشاء الحساب بنجاح ✓" : "Account created successfully ✓");
      setTimeout(() => setToast(null), 3500);
    } catch {
      setErrors((prev) => ({
        ...prev,
        email: isRtl ? "فشل إنشاء الحساب. تأكد من البريد والصلاحية." : "Failed to create account. Check email and permissions.",
      }));
    } finally {
      setLoading(false);
    }
  };

  const handleRoleChange = async (userId: string, nextRole: Role) => {
    await api.adminUsers.update(userId, { role: nextRole });
    await refreshUsers();
    setToast(isRtl ? "تم تحديث الدور بنجاح" : "Role updated successfully");
    setTimeout(() => setToast(null), 3000);
  };

  const handleDelete = async (userId: string, fullNameValue: string) => {
    const confirmed = window.confirm(
      isRtl ? `هل تريد حذف المستخدم ${fullNameValue}؟` : `Delete user ${fullNameValue}?`,
    );
    if (!confirmed) return;

    await api.adminUsers.delete(userId);
    await refreshUsers();
    setToast(isRtl ? "تم حذف المستخدم" : "User deleted");
    setTimeout(() => setToast(null), 3000);
  };

  const inputCls = (hasErr?: boolean) =>
    [
      "w-full rounded-lg border bg-surface px-3 py-2.5 text-sm text-slate-900",
      "placeholder:text-slate-400 transition-colors focus:outline-none focus:ring-2",
      hasErr
        ? "border-red-400 focus:border-red-500 focus:ring-red-200"
        : "border-border focus:border-brand-500 focus:ring-brand-200",
    ].join(" ");

  const filteredRoster = useMemo(() => {
    return roster.filter((row) => {
      const matchesSearch =
        !search.trim() ||
        row.fullName.toLowerCase().includes(search.toLowerCase()) ||
        row.email.toLowerCase().includes(search.toLowerCase());
      const matchesRole = roleFilter === "all" || row.role === roleFilter;
      const matchesStatus =
        statusFilter === "all" ||
        (statusFilter === "active" ? row.isActive : !row.isActive);

      return matchesSearch && matchesRole && matchesStatus;
    });
  }, [roster, roleFilter, search, statusFilter]);

  return (
    <>
      <div className="space-y-8">
        <div className="page-heading">
          <div>
            <h1 className="page-title">{isRtl ? "إدارة المسؤولين" : "Admin Management"}</h1>
            <p className="page-subtitle">
              {isRtl
                ? "إضافة المستخدمين وتصفيتهم وتعديل الأدوار وحذف الحسابات"
                : "Create users, filter roster, update roles, and delete accounts"}
            </p>
          </div>
        </div>

        <section className="rounded-xl border border-border bg-surface p-6 shadow-sm">
          <h2 className="mb-5 flex items-center gap-2 text-sm font-semibold text-slate-700">
            <UserPlus className="h-4 w-4 text-brand-600" aria-hidden="true" />
            {isRtl ? "إنشاء حساب جديد" : "Create New Account"}
          </h2>

          <form onSubmit={handleSubmit} noValidate className="space-y-4">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="fullName" className="mb-1 block text-sm font-medium text-slate-700">
                  {isRtl ? "الاسم الكامل" : "Full Name"}
                </label>
                <input
                  id="fullName"
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className={inputCls(!!errors.fullName)}
                />
                {errors.fullName && <p className="mt-1 text-xs text-red-600">{errors.fullName}</p>}
              </div>

              <div>
                <label htmlFor="email" className="mb-1 block text-sm font-medium text-slate-700">
                  {isRtl ? "البريد الإلكتروني" : "Email"}
                </label>
                <input
                  id="email"
                  type="email"
                  dir="ltr"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className={inputCls(!!errors.email)}
                />
                {errors.email && <p className="mt-1 text-xs text-red-600">{errors.email}</p>}
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="password" className="mb-1 block text-sm font-medium text-slate-700">
                  {isRtl ? "كلمة المرور" : "Password"}
                </label>
                <input
                  id="password"
                  type="password"
                  dir="ltr"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className={inputCls(!!errors.password)}
                />
                {errors.password && <p className="mt-1 text-xs text-red-600">{errors.password}</p>}
              </div>

              <div>
                <label htmlFor="role" className="mb-1 block text-sm font-medium text-slate-700">
                  {isRtl ? "الدور" : "Role"}
                </label>
                <select
                  id="role"
                  value={role}
                  onChange={(e) => setRole(e.target.value as "admin" | "viewer")}
                  className={inputCls()}
                >
                  <option value="admin">{isRtl ? "مسؤول نظام" : "Admin"}</option>
                  <option value="viewer">{isRtl ? "مشاهد / محلل" : "Viewer"}</option>
                </select>
              </div>
            </div>

            <button type="submit" disabled={loading} className="btn-primary">
              {loading ? (isRtl ? "جارٍ الإنشاء…" : "Creating…") : (isRtl ? "إنشاء الحساب" : "Create Account")}
            </button>
          </form>
        </section>

        <section className="rounded-xl border border-border bg-surface shadow-sm overflow-hidden">
          <div className="border-b border-border px-6 py-4">
            <h2 className="text-sm font-semibold text-slate-700">
              {isRtl ? "المستخدمون الحاليون" : "Current Users"}
              <span className="ms-2 rounded-full bg-brand-100 px-2 py-0.5 text-xs font-medium text-brand-800">
                {filteredRoster.length}
              </span>
            </h2>
          </div>

          <div className="grid grid-cols-1 gap-3 border-b border-border bg-surface-muted px-6 py-4 md:grid-cols-3">
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={isRtl ? "بحث بالاسم أو البريد" : "Search by name or email"}
              className={inputCls()}
            />

            <select value={roleFilter} onChange={(e) => setRoleFilter(e.target.value as "all" | Role)} className={inputCls()}>
              <option value="all">{isRtl ? "كل الأدوار" : "All roles"}</option>
              <option value="super_admin">{isRtl ? "مسؤول خارق" : "Super Admin"}</option>
              <option value="admin">{isRtl ? "مسؤول" : "Admin"}</option>
              <option value="viewer">{isRtl ? "مشاهد" : "Viewer"}</option>
            </select>

            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value as "all" | "active" | "inactive")} className={inputCls()}>
              <option value="all">{isRtl ? "كل الحالات" : "All statuses"}</option>
              <option value="active">{isRtl ? "نشط" : "Active"}</option>
              <option value="inactive">{isRtl ? "غير نشط" : "Inactive"}</option>
            </select>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border bg-surface-muted text-xs font-semibold uppercase tracking-wide text-slate-500">
                  <th className="px-6 py-3 text-start">{isRtl ? "الاسم" : "Name"}</th>
                  <th className="px-6 py-3 text-start">{isRtl ? "البريد" : "Email"}</th>
                  <th className="px-6 py-3 text-start">{isRtl ? "الدور / الصلاحيات" : "Role / Permissions"}</th>
                  <th className="px-6 py-3 text-start">{isRtl ? "الحالة" : "Status"}</th>
                  <th className="px-6 py-3 text-start">{isRtl ? "تاريخ الإنشاء" : "Created"}</th>
                  <th className="px-6 py-3 text-start">{isRtl ? "إجراءات" : "Actions"}</th>
                </tr>
              </thead>

              <tbody className="divide-y divide-border">
                {tableLoading && (
                  <tr>
                    <td className="px-6 py-6 text-center text-slate-500" colSpan={6}>
                      {isRtl ? "جارٍ التحميل..." : "Loading..."}
                    </td>
                  </tr>
                )}

                {!tableLoading && filteredRoster.map((row) => {
                  const meta = ROLE_LABELS[row.role];
                  const isSelf = row.id === user?.userId;

                  return (
                    <tr key={row.id} className="transition-colors hover:bg-surface-subtle">
                      <td className="px-6 py-3 font-medium text-slate-800">{row.fullName}</td>
                      <td className="px-6 py-3 text-slate-500" dir="ltr">{row.email}</td>
                      <td className="px-6 py-3">
                        <select
                          value={row.role}
                          disabled={isSelf && row.role === "super_admin"}
                          onChange={(e) => handleRoleChange(row.id, e.target.value as Role)}
                          className="w-full rounded-md border border-border bg-surface px-2 py-1 text-xs"
                        >
                          <option value="viewer">viewer</option>
                          <option value="admin">admin</option>
                          <option value="super_admin">super_admin</option>
                        </select>
                        <span className={`mt-2 inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${meta.cls}`}>
                          {meta.ar}
                        </span>
                      </td>
                      <td className="px-6 py-3">
                        <span className={row.isActive ? "badge badge-active" : "badge badge-critical"}>
                          {row.isActive ? (isRtl ? "نشط" : "Active") : (isRtl ? "غير نشط" : "Inactive")}
                        </span>
                      </td>
                      <td className="px-6 py-3 text-slate-400" dir="ltr">{row.createdAt}</td>
                      <td className="px-6 py-3">
                        <button
                          onClick={() => handleDelete(row.id, row.fullName)}
                          disabled={isSelf && row.role === "super_admin"}
                          className="inline-flex items-center gap-1 rounded-md border border-red-200 px-2 py-1 text-xs text-red-600 hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-40"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                          {isRtl ? "حذف" : "Delete"}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      {toast && (
        <div
          role="status"
          aria-live="polite"
          className="fixed bottom-6 left-1/2 z-50 flex -translate-x-1/2 items-center gap-3 rounded-xl bg-emerald-700 px-5 py-3 text-sm font-medium text-white shadow-xl"
        >
          <CheckCircle2 className="h-5 w-5 shrink-0" aria-hidden="true" />
          <span>{toast}</span>
          <button onClick={() => setToast(null)} aria-label="Dismiss" className="ms-2 opacity-70 hover:opacity-100">
            <X className="h-4 w-4" />
          </button>
        </div>
      )}
    </>
  );
}

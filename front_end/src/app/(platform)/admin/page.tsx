"use client";

import { useEffect, useMemo, useState } from "react";
import { Shield, ArrowUpCircle } from "lucide-react";

import ProtectedRoute from "@/components/auth/ProtectedRoute";
import { useAuth } from "@/contexts/AuthContext";
import { usePermission } from "@/hooks/usePermission";
import { api } from "@/lib/api";
import type { Role } from "@/types/auth";

type UserRow = {
  userId: string;
  fullName: string;
  email: string;
  roles: Role[];
  isActive: boolean;
  createdAt: string;
  lastLogin: string | null;
};

export default function AdminUsersPage() {
  const { user } = useAuth();
  const isRtl = user?.preferredLang === "ar";
  const canManageUsers = usePermission("user.write");

  const [users, setUsers] = useState<UserRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState<"all" | "viewer" | "admin">("all");
  const [search, setSearch] = useState("");

  const loadUsers = async () => {
    const { data } = await api.adminUsers.list();
    const rows = (data.users ?? []) as Array<{
      userId: string;
      fullName: string;
      email: string;
      roles: string[];
      isActive: boolean;
      createdAt: string;
      lastLogin: string | null;
    }>;

    setUsers(
      rows.map((row) => {
        const mappedRoles: Role[] = [];
        if (row.roles.includes("super_admin")) mappedRoles.push("super_admin");
        if (row.roles.includes("admin")) mappedRoles.push("admin");
        if (row.roles.includes("viewer") || mappedRoles.length === 0) mappedRoles.push("viewer");

        return {
          userId: row.userId,
          fullName: row.fullName,
          email: row.email,
          roles: mappedRoles,
          isActive: row.isActive,
          createdAt: row.createdAt,
          lastLogin: row.lastLogin,
        };
      }),
    );
  };

  useEffect(() => {
    const run = async () => {
      try {
        await loadUsers();
      } finally {
        setLoading(false);
      }
    };

    run();
  }, []);

  const handlePromote = async (targetUserId: string) => {
    await api.adminUsers.update(targetUserId, { role: "admin" });
    await loadUsers();
  };

  const filteredUsers = useMemo(() => {
    return users.filter((entry) => {
      const role = entry.roles.includes("admin") ? "admin" : "viewer";
      const roleOk = filter === "all" || filter === role;
      const searchOk =
        !search.trim() ||
        entry.fullName.toLowerCase().includes(search.toLowerCase()) ||
        entry.email.toLowerCase().includes(search.toLowerCase());
      return roleOk && searchOk;
    });
  }, [filter, search, users]);

  return (
    <ProtectedRoute requiredPermissions={["user.read"]}>
      <div className="space-y-6">
        <div className="page-heading">
          <div>
            <h1 className="page-title">
              {isRtl ? "لوحة المشرف – إدارة المستخدمين" : "Admin Panel – User Management"}
            </h1>
            <p className="page-subtitle">
              {isRtl
                ? "عرض المستخدمين وترقية المشاهدين إلى مسؤولين"
                : "View users and promote viewers to admins"}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap gap-3">
          {[
            { label: isRtl ? "إجمالي المستخدمين" : "Total Users", value: users.length },
            { label: isRtl ? "نشطون" : "Active", value: users.filter((u) => u.isActive).length },
            { label: isRtl ? "مسؤولون" : "Admins", value: users.filter((u) => u.roles.includes("admin") || u.roles.includes("super_admin")).length },
          ].map((chip) => (
            <div
              key={chip.label}
              className="flex items-center gap-2 rounded-lg border border-border bg-surface px-4 py-2 shadow-card"
            >
              <Shield className="h-4 w-4 text-brand-600" />
              <span className="text-xs text-slate-500">{chip.label}:</span>
              <span className="text-sm font-bold text-slate-800">{chip.value}</span>
            </div>
          ))}
        </div>

        <section className="rounded-xl border border-border bg-surface shadow-sm overflow-hidden">
          <div className="grid grid-cols-1 gap-3 border-b border-border bg-surface-muted px-6 py-4 md:grid-cols-2">
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={isRtl ? "بحث بالاسم أو البريد" : "Search by name or email"}
              className="w-full rounded-lg border border-border bg-surface px-3 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-200"
            />

            <select
              value={filter}
              onChange={(e) => setFilter(e.target.value as "all" | "viewer" | "admin")}
              className="w-full rounded-lg border border-border bg-surface px-3 py-2.5 text-sm text-slate-900 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-200"
            >
              <option value="all">{isRtl ? "كل المستخدمين" : "All users"}</option>
              <option value="viewer">{isRtl ? "مشاهدون" : "Viewers"}</option>
              <option value="admin">{isRtl ? "مسؤولون" : "Admins"}</option>
            </select>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border bg-surface-muted text-xs font-semibold uppercase tracking-wide text-slate-500">
                  <th className="px-6 py-3 text-start">{isRtl ? "الاسم" : "Name"}</th>
                  <th className="px-6 py-3 text-start">{isRtl ? "البريد" : "Email"}</th>
                  <th className="px-6 py-3 text-start">{isRtl ? "الدور" : "Role"}</th>
                  <th className="px-6 py-3 text-start">{isRtl ? "آخر تسجيل" : "Last Login"}</th>
                  <th className="px-6 py-3 text-start">{isRtl ? "إجراء" : "Action"}</th>
                </tr>
              </thead>

              <tbody className="divide-y divide-border">
                {loading && (
                  <tr>
                    <td className="px-6 py-6 text-center text-slate-500" colSpan={5}>
                      {isRtl ? "جارٍ التحميل..." : "Loading..."}
                    </td>
                  </tr>
                )}

                {!loading && filteredUsers.map((entry) => {
                  const isViewerOnly = entry.roles.length === 1 && entry.roles[0] === "viewer";
                  return (
                    <tr key={entry.userId} className="hover:bg-surface-subtle">
                      <td className="px-6 py-3 font-medium text-slate-800">{entry.fullName}</td>
                      <td className="px-6 py-3 text-slate-500" dir="ltr">{entry.email}</td>
                      <td className="px-6 py-3">
                        <span className="rounded-full bg-brand-50 px-2.5 py-1 text-xs font-semibold text-brand-700">
                          {entry.roles.join(", ")}
                        </span>
                      </td>
                      <td className="px-6 py-3 text-slate-500" dir="ltr">
                        {entry.lastLogin ? new Date(entry.lastLogin).toLocaleString() : (isRtl ? "لا يوجد" : "Never")}
                      </td>
                      <td className="px-6 py-3">
                        {canManageUsers ? (
                          <button
                            onClick={() => handlePromote(entry.userId)}
                            disabled={!isViewerOnly}
                            className="inline-flex items-center gap-1 rounded-md border border-brand-200 px-2 py-1 text-xs text-brand-700 hover:bg-brand-50 disabled:cursor-not-allowed disabled:opacity-40"
                          >
                            <ArrowUpCircle className="h-3.5 w-3.5" />
                            {isRtl ? "ترقية إلى مسؤول" : "Promote to Admin"}
                          </button>
                        ) : (
                          <span className="text-xs text-slate-400">
                            {isRtl ? "قراءة فقط" : "Read only"}
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <p className="border-t border-border px-6 py-3 text-xs text-slate-500">
            {isRtl
              ? "بعد الترقية، سيظهر قسم رفع الملفات للمستخدم عند تسجيل الدخول مرة أخرى."
              : "After promotion, the upload section appears for that user after re-login."}
          </p>
        </section>
      </div>
    </ProtectedRoute>
  );
}

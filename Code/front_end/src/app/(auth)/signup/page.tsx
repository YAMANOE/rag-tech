"use client";

/**
 * Sign Up page — public, unauthenticated.
 * Registers a new 'viewer' account only (role is hardcoded; not user-selectable).
 * Arabic-first with inline English sub-labels.
 */

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Loader2, Eye, EyeOff, ShieldCheck, CheckCircle2, X } from "lucide-react";

import { api } from "@/lib/api";

// ─── Toast ────────────────────────────────────────────────────────────────────

function Toast({ message, onClose }: { message: string; onClose: () => void }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="fixed bottom-6 left-1/2 z-50 -translate-x-1/2 flex items-center gap-3 rounded-xl bg-emerald-700 px-5 py-3 text-sm font-medium text-white shadow-xl"
    >
      <CheckCircle2 className="h-5 w-5 shrink-0" aria-hidden="true" />
      <span>{message}</span>
      <button
        onClick={onClose}
        aria-label="Dismiss notification"
        className="ms-2 opacity-70 hover:opacity-100"
      >
        <X className="h-4 w-4" />
      </button>
    </div>
  );
}

// ─── Page ─────────────────────────────────────────────────────────────────────

export default function SignUpPage() {
  const router = useRouter();

  const [fullName,  setFullName]  = useState("");
  const [email,     setEmail]     = useState("");
  const [password,  setPassword]  = useState("");
  const [showPwd,   setShowPwd]   = useState(false);
  const [loading,   setLoading]   = useState(false);
  const [toast,     setToast]     = useState<string | null>(null);
  const [errors,    setErrors]    = useState<Record<string, string>>({});

  // ── Validation ──────────────────────────────────────────────────────────────
  const validate = () => {
    const e: Record<string, string> = {};
    if (!fullName.trim())
      e.fullName = "الاسم الكامل مطلوب.";
    if (!email.trim() || !email.includes("@"))
      e.email = "يرجى إدخال بريد إلكتروني صحيح.";
    if (password.length < 8)
      e.password = "كلمة المرور يجب أن تكون 8 أحرف على الأقل.";
    return e;
  };

  // ── Submit ──────────────────────────────────────────────────────────────────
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
      await api.auth.register({
        fullName: fullName.trim(),
        email: email.trim().toLowerCase(),
        password,
      });
      setLoading(false);
      setToast("تم إنشاء حسابك بنجاح! سيتم توجيهك لتسجيل الدخول… ✓");
      setTimeout(() => router.push("/login"), 2000);
    } catch {
      setLoading(false);
      setErrors({
        email: "تعذر إنشاء الحساب. قد يكون البريد مستخدمًا بالفعل.",
      });
    }
  };

  const inputCls = (hasErr?: boolean) =>
    [
      "w-full rounded-lg border px-3 py-2.5 text-sm text-slate-900 bg-surface",
      "placeholder:text-slate-400 focus:outline-none focus:ring-2 transition-colors",
      hasErr
        ? "border-red-400 focus:border-red-500 focus:ring-red-200"
        : "border-border focus:border-brand-500 focus:ring-brand-200",
    ].join(" ");

  // ── Render ──────────────────────────────────────────────────────────────────
  return (
    <>
      <main
        dir="rtl"
        className="flex min-h-screen items-center justify-center bg-brand-950 p-4"
      >
        <div className="w-full max-w-sm rounded-2xl bg-surface p-8 shadow-2xl">

          {/* Branding */}
          <div className="mb-8 text-center">
            <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-brand-700 shadow">
              <ShieldCheck className="h-7 w-7 text-white" aria-hidden="true" />
            </div>
            <h1 className="text-xl font-bold text-slate-900">
              إنشاء حساب جديد
            </h1>
            <p className="mt-0.5 text-xs font-medium text-brand-600">
              Create New Account
            </p>
            <p className="mt-1 text-sm text-slate-500">
              وزارة الاقتصاد الرقمي — المملكة الأردنية الهاشمية
            </p>
          </div>

          {/* Role notice */}
          <div className="mb-5 rounded-lg border border-brand-200 bg-brand-50 px-4 py-3 text-xs text-brand-700">
            سيتم تسجيلك كـ{" "}
            <span className="font-semibold">مشاهد / محلل</span>
            {" "}— يمكن للمسؤول ترقية الصلاحيات لاحقاً.
          </div>

          {/* Form */}
          <form onSubmit={handleSubmit} noValidate className="space-y-4">

            {/* Full Name */}
            <div>
              <label htmlFor="fullName" className="mb-1 block text-sm font-medium text-slate-700">
                الاسم الكامل
                <span className="ms-1 text-xs font-normal text-slate-400">Full Name</span>
              </label>
              <input
                id="fullName"
                type="text"
                autoComplete="name"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="مثال: سارة الخالدي"
                className={inputCls(!!errors.fullName)}
              />
              {errors.fullName && (
                <p role="alert" className="mt-1 text-xs text-red-600">{errors.fullName}</p>
              )}
            </div>

            {/* Email */}
            <div>
              <label htmlFor="email" className="mb-1 block text-sm font-medium text-slate-700">
                البريد الإلكتروني
                <span className="ms-1 text-xs font-normal text-slate-400">Email</span>
              </label>
              <input
                id="email"
                type="email"
                dir="ltr"
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@mot.gov.jo"
                className={inputCls(!!errors.email)}
              />
              {errors.email && (
                <p role="alert" className="mt-1 text-xs text-red-600">{errors.email}</p>
              )}
            </div>

            {/* Password */}
            <div>
              <label htmlFor="password" className="mb-1 block text-sm font-medium text-slate-700">
                كلمة المرور
                <span className="ms-1 text-xs font-normal text-slate-400">Password</span>
              </label>
              <div className="relative">
                <input
                  id="password"
                  type={showPwd ? "text" : "password"}
                  dir="ltr"
                  autoComplete="new-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className={inputCls(!!errors.password) + " pe-10"}
                />
                <button
                  type="button"
                  onClick={() => setShowPwd((v) => !v)}
                  aria-label={showPwd ? "إخفاء كلمة المرور" : "إظهار كلمة المرور"}
                  className="absolute inset-y-0 end-0 flex items-center pe-3 text-slate-400 hover:text-slate-600"
                >
                  {showPwd ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
              {errors.password ? (
                <p role="alert" className="mt-1 text-xs text-red-600">{errors.password}</p>
              ) : (
                <p className="mt-1 text-xs text-slate-400">8 أحرف على الأقل · min 8 characters</p>
              )}
            </div>

            <button
              type="submit"
              disabled={loading}
              className="btn-primary w-full justify-center"
            >
              {loading && <Loader2 className="h-4 w-4 animate-spin" />}
              {loading ? "جارٍ الإنشاء…" : "إنشاء الحساب · Sign Up"}
            </button>
          </form>

          <p className="mt-5 text-center text-xs text-slate-500">
            لديك حساب بالفعل؟{" "}
            <Link
              href="/login"
              className="font-medium text-brand-700 underline-offset-2 hover:underline"
            >
              تسجيل الدخول · Sign In
            </Link>
          </p>

          <p className="mt-3 text-center text-xs text-slate-400">
            للمستخدمين المرخّصين فقط · جميع الجلسات مراقَبة
          </p>
        </div>
      </main>

      {toast && <Toast message={toast} onClose={() => setToast(null)} />}
    </>
  );
}

"use client";

/**
 * Login page — public, unauthenticated.
 * Arabic-first with inline English sub-labels.
 * In development mode, a credential hint is shown automatically.
 */

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Loader2, Eye, EyeOff } from "lucide-react";

import { useAuth } from "@/contexts/AuthContext";

export default function LoginPage() {
  const router       = useRouter();
  const { login }    = useAuth();

  const [email,    setEmail]    = useState("");
  const [password, setPassword] = useState("");
  const [showPwd,  setShowPwd]  = useState(false);
  const [loading,  setLoading]  = useState(false);
  const [error,    setError]    = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (!email.trim() || !password) {
      setError("يرجى إدخال البريد الإلكتروني وكلمة المرور.");
      return;
    }

    setLoading(true);
    try {
      const signedInUser = await login({ email: email.trim().toLowerCase(), password });

      if (signedInUser.roles.includes("super_admin")) {
        router.push("/admin/manage-users");
      } else if (signedInUser.roles.includes("admin")) {
        router.push("/admin");
      } else {
        router.push("/assistant");
      }
    } catch {
      setError("بيانات الدخول غير صحيحة. يرجى المحاولة مجدداً.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main
      dir="rtl"
      className="flag-bg flex min-h-screen items-center justify-center p-4"
    >
      {/* Card — parchment-white with warm red glow shadow */}
      <div className="w-full max-w-sm rounded-2xl bg-parchment-50 p-8 ring-1 ring-[#8B0000]/15"
        style={{ boxShadow: "0 8px 48px rgba(139,0,0,0.35), 0 2px 8px rgba(0,0,0,0.4)" }}
      >

        {/* Branding */}
        <div className="mb-8 text-center">
          <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-brand-700 shadow">
            <svg viewBox="0 0 24 24" className="h-7 w-7 text-[#D2B48C]" fill="currentColor" aria-hidden="true">
              <polygon points="12,2 13.74,8.4 19.82,5.77 15.9,11.11 21.75,14.22 15.13,14.49 16.34,21.01 12,16 7.66,21.01 8.87,14.49 2.25,14.22 8.1,11.11 4.18,5.77 10.26,8.4" />
            </svg>
          </div>
          <h1 className="font-arabic text-2xl font-bold text-slate-900">
            الْأُنْس
          </h1>
          <p className="mt-0.5 text-xs font-medium text-brand-600">
            رفيقك الذكي في استكشاف التشريعات الأردنية
          </p>
          <p className="mt-1 text-sm text-slate-500">
            وزارة الاقتصاد الرقمي — المملكة الأردنية الهاشمية
          </p>
        </div>

        {/* Form */}
        <form onSubmit={handleSubmit} noValidate className="space-y-4">
          <div>
            <label
              htmlFor="email"
              className="mb-1 block text-sm font-medium text-slate-700"
            >
              البريد الإلكتروني
              <span className="ms-1 text-xs font-normal text-slate-400">
                Email address
              </span>
            </label>
            <input
              id="email"
              type="email"
              autoComplete="email"
              required
              dir="ltr"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@mot.gov.jo"
              className="w-full rounded-lg border border-border bg-surface px-3 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-200"
            />
          </div>

          <div>
            <label
              htmlFor="password"
              className="mb-1 block text-sm font-medium text-slate-700"
            >
              كلمة المرور
              <span className="ms-1 text-xs font-normal text-slate-400">
                Password
              </span>
            </label>
            <div className="relative">
              <input
                id="password"
                type={showPwd ? "text" : "password"}
                autoComplete="current-password"
                required
                dir="ltr"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full rounded-lg border border-border bg-surface pe-10 px-3 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-200"
              />
              <button
                type="button"
                onClick={() => setShowPwd((v) => !v)}
                aria-label={showPwd ? "إخفاء كلمة المرور" : "إظهار كلمة المرور"}
                className="absolute inset-y-0 end-0 flex items-center pe-3 text-slate-400 hover:text-slate-600"
              >
                {showPwd ? (
                  <EyeOff className="h-4 w-4" />
                ) : (
                  <Eye className="h-4 w-4" />
                )}
              </button>
            </div>
          </div>

          {error && (
            <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={loading}
            className="btn-primary w-full justify-center"
          >
            {loading && <Loader2 className="h-4 w-4 animate-spin" />}
            {loading ? "جارٍ تسجيل الدخول…" : "تسجيل الدخول · Sign In"}
          </button>
        </form>

        <p className="mt-6 text-center text-xs text-slate-400">
          للمستخدمين المرخّصين فقط · جميع الجلسات مراقَبة
        </p>

        <p className="mt-3 text-center text-xs text-slate-500">
          لا تملك حساباً؟{" "}
          <Link
            href="/signup"
            className="font-medium text-brand-700 underline-offset-2 hover:underline"
          >
            إنشاء حساب مشاهد · Sign Up
          </Link>
        </p>
      </div>
    </main>
  );
}


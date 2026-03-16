"use client";

/**
 * Legal Project Upload page — one-box experience.
 * ─────────────────────────────────────────────────────────────────────────────
 * Permission-gated (regulation.upload). Renders a 403 card for viewers.
 *
 * On successful submit:
 *  1. Appends a PROJECT_UPLOAD entry to in-memory mockAuditLogs.
 *  2. Increments the shared mock total (reflected on the Legislation page).
 *  3. Shows a success toast, then navigates back to /legislation.
 * ─────────────────────────────────────────────────────────────────────────────
 */

import { useState, useRef, useCallback } from "react";
import { useRouter } from "next/navigation";
import {
  Upload,
  FileText,
  X,
  CheckCircle2,
  AlertTriangle,
  Loader2,
  ShieldOff,
  ArrowRight,
} from "lucide-react";

import ProtectedRoute from "@/components/auth/ProtectedRoute";
import { useAuth }    from "@/contexts/AuthContext";
import { notificationStore } from "@/lib/notificationStore";
import { api } from "@/lib/api";

// ─── Conflict Analysis types & mock data ─────────────────────────────────────
type AnalysisState = "idle" | "analyzing" | "conflicts_found" | "no_conflicts";

const MOCK_CONFLICT_ITEMS = [
  {
    law:     "قانون العمل الأردني رقم 8 لسنة 1996",
    article: "المادة 14 فقرة (3)",
    summary: "تعارض في أحكام الاحتجاز الضريبي الإلزامي للمنشآت الجديدة",
  },
  {
    law:     "قانون ضريبة المبيعات رقم 29 لسنة 2009",
    article: "المادة 8 فقرة (2)",
    summary: "إعفاءات متضاربة مع الأحكام الانتقالية للمشروع المقترح",
  },
];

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

// ─── 403 Fallback ─────────────────────────────────────────────────────────────

function AccessDenied() {
  const router = useRouter();
  return (
    <div className="flex min-h-[65vh] flex-col items-center justify-center gap-5 text-center px-4">
      <div className="rounded-full bg-red-50 p-5">
        <ShieldOff className="h-12 w-12 text-red-500" aria-hidden="true" />
      </div>
      <div>
        <h2 className="text-xl font-bold text-slate-800">
          403 — وصول مرفوض · Access Denied
        </h2>
        <p className="mt-1 text-sm text-slate-500">
          ليس لديك صلاحية رفع المشاريع القانونية.
        </p>
        <p className="mt-1 text-xs text-slate-400" dir="ltr">
          Required permission:{" "}
          <code className="rounded bg-slate-100 px-1">regulation.upload</code>
        </p>
      </div>
      <button
        onClick={() => router.back()}
        className="btn-secondary inline-flex items-center gap-2"
      >
        <ArrowRight className="h-4 w-4" aria-hidden="true" />
        العودة · Go back
      </button>
    </div>
  );
}

// ─── Page shell ───────────────────────────────────────────────────────────────

export default function LegislationUploadPage() {
  return (
    <ProtectedRoute
      requiredPermissions={["regulation.upload"]}
      fallback={<AccessDenied />}
    >
      <UploadForm />
    </ProtectedRoute>
  );
}

// ─── Upload form ──────────────────────────────────────────────────────────────

function UploadForm() {
  const router   = useRouter();
  const { user } = useAuth();
  const isRtl    = user?.preferredLang === "ar";

  const [file,          setFile]          = useState<File | null>(null);
  const [fileError,     setFileError]     = useState<string | null>(null);
  const [dragging,      setDragging]      = useState(false);
  const [loading,       setLoading]       = useState(false);
  const [toast,         setToast]         = useState<string | null>(null);
  const [analysisState, setAnalysisState] = useState<AnalysisState>("idle");
  const analysisCountRef                  = useRef(0);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // ── File validation ───────────────────────────────────────────────────────

  const isValidFile = (f: File) =>
    f.type === "application/pdf" ||
    f.type === "application/json" ||
    f.name.endsWith(".pdf") ||
    f.name.endsWith(".json");

  const acceptFile = useCallback(
    (f: File) => {
      if (!isValidFile(f)) {
        setFileError(
          isRtl ? "يُقبل ملف PDF أو JSON فقط." : "Only PDF or JSON files are accepted.",
        );
        return;
      }
      setFileError(null);
      setFile(f);
      // Automatically trigger conflict analysis
      setAnalysisState("analyzing");
      setTimeout(() => {
        analysisCountRef.current += 1;
        const hasConflict = analysisCountRef.current % 2 === 1;
        const newState: AnalysisState = hasConflict ? "conflicts_found" : "no_conflicts";
        setAnalysisState(newState);

        // Push real-time notification to the Navbar
        const projectName = f.name.replace(/\.[^/.]+$/, ""); // strip extension
        if (hasConflict) {
          notificationStore.push({
            titleAr:   "تو اكتشاف تعارض قانوني",
            titleEn:   "Legal Conflict Detected",
            bodyAr:    `تعارض قانوني: ${projectName} يتعارض مع قانون العمل المادة 14`,
            bodyEn:    `Conflict: "${projectName}" conflicts with Labour Law Art. 14`,
            severity:  "conflict_alert",
            timestamp: new Date().toISOString(),
          });
        } else {
          notificationStore.push({
            titleAr:   "تمت المعالجة بنجاح",
            titleEn:   "Processing Successful",
            bodyAr:    `لا يوجد تعارضات لمشروع ${projectName}`,
            bodyEn:    `No conflicts found for project "${projectName}"`,
            severity:  "success",
            timestamp: new Date().toISOString(),
          });
        }
      }, 2000);    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [isRtl],
  );

  const onDrop = useCallback(
    (e: React.DragEvent<HTMLDivElement>) => {
      e.preventDefault();
      setDragging(false);
      const f = e.dataTransfer.files[0];
      if (f) acceptFile(f);
    },
    [acceptFile],
  );

  // ── Submit ────────────────────────────────────────────────────────────────

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) {
      setFileError(isRtl ? "يرجى اختيار ملف المشروع." : "Please select a project file.");
      return;
    }
    setFileError(null);
    setLoading(true);

    try {
      // Upload file to the real backend pipeline
      const formData = new FormData();
      formData.append("file", file);

      const { data } = await api.regulations.upload(formData);

      // Push success notification
      const projectName = file.name.replace(/\.[^/.]+$/, "");
      notificationStore.push({
        titleAr:   "تمت المعالجة بنجاح",
        titleEn:   "Processing Successful",
        bodyAr:    `تم معالجة ${projectName} — ${data.section_count ?? 0} أقسام، ${data.entity_count ?? 0} جهات`,
        bodyEn:    `Processed "${projectName}" — ${data.section_count ?? 0} sections, ${data.entity_count ?? 0} entities`,
        severity:  "success",
        timestamp: new Date().toISOString(),
      });

      setToast(
        isRtl
          ? `تم رفع المشروع "${file.name}" بنجاح ✓`
          : `Project "${file.name}" uploaded successfully ✓`,
      );
      setTimeout(() => router.push("/legislation"), 1800);
    } catch {
      setFileError(
        isRtl ? "فشل الرفع. يرجى المحاولة مرة أخرى." : "Upload failed. Please try again.",
      );
    } finally {
      setLoading(false);
    }
  };

  // ── Render ────────────────────────────────────────────────────────────────

  return (
    <>
      {/* Outer wrapper: centres the card both horizontally and vertically */}
      <div className="flex min-h-[calc(100vh-8rem)] items-center justify-center px-4 py-10">
        <div className="w-full max-w-xl space-y-6">

          {/* Page heading */}
          <div className="text-center">
            <h1 className="page-title">
              {isRtl ? "رفع مشروع قانوني جديد" : "Upload New Legal Project"}
            </h1>
            <p className="page-subtitle mt-1">
              {isRtl
                ? "أضف ملف المشروع ليتم تحليله ودمجه في النظام"
                : "Add the project file to be analyzed and integrated into the system"}
            </p>
          </div>

          <form onSubmit={handleSubmit} noValidate>

            {/* ── Drop zone card ──────────────────────────────────────── */}
            <div
              role="button"
              tabIndex={0}
              aria-label={
                isRtl
                  ? "اسحب ملف المشروع هنا أو انقر للاختيار"
                  : "Drag project file here or click to select"
              }
              onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
              onClick={() => fileInputRef.current?.click()}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  fileInputRef.current?.click();
                }
              }}
              className={[
                "flex flex-col items-center justify-center gap-4 rounded-2xl",
                "border-2 border-dashed px-8 py-16 cursor-pointer select-none",
                "transition-colors duration-150",
                dragging
                  ? "border-brand-500 bg-brand-50"
                  : fileError
                  ? "border-red-400 bg-red-50"
                  : "border-border bg-surface hover:border-brand-400 hover:bg-brand-50",
              ].join(" ")}
            >
              {file ? (
                <>
                  <FileText className="h-14 w-14 text-brand-600" aria-hidden="true" />
                  <div className="text-center">
                    <p className="text-base font-semibold text-slate-800">{file.name}</p>
                    <p className="mt-0.5 text-sm text-slate-400">
                      {Math.round(file.size / 1024)} KB
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={(e) => { e.stopPropagation(); setFile(null); setFileError(null); setAnalysisState("idle"); }}
                    aria-label={isRtl ? "إزالة الملف" : "Remove file"}
                    className="flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm text-red-500 hover:bg-red-50 hover:text-red-700 transition-colors"
                  >
                    <X className="h-3.5 w-3.5" aria-hidden="true" />
                    {isRtl ? "إزالة الملف" : "Remove file"}
                  </button>
                </>
              ) : (
                <>
                  <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-brand-100">
                    <Upload className="h-8 w-8 text-brand-600" aria-hidden="true" />
                  </div>
                  <div className="text-center">
                    <p className="text-sm font-medium text-slate-700">
                      {isRtl
                        ? "اسحب ملف المشروع هنا أو انقر للاختيار"
                        : "Drag project file here, or click to select"}
                    </p>
                    <p className="mt-1 text-xs text-slate-400">PDF · JSON — max 20 MB</p>
                  </div>
                </>
              )}
            </div>

            {/* Hidden file input */}
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.json,application/pdf,application/json"
              className="sr-only"
              aria-hidden="true"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) acceptFile(f);
                e.target.value = "";
              }}
            />

            {fileError && (
              <p role="alert" className="mt-2 text-center text-xs text-red-600">
                {fileError}
              </p>
            )}

            {/* ── Actions ────────────────────────────────────────────── */}
            <div className="mt-6 flex items-center justify-between gap-3">
              <button
                type="button"
                onClick={() => router.back()}
                disabled={loading}
                className="btn-secondary"
              >
                {isRtl ? "إلغاء" : "Cancel"}
              </button>

              <button
                type="submit"
                disabled={loading || !file}
                className="btn-primary min-w-[160px] justify-center"
              >
                {loading ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    {isRtl ? "جارٍ الرفع…" : "Uploading…"}
                  </>
                ) : (
                  <>
                    <Upload className="h-4 w-4" aria-hidden="true" />
                    {isRtl ? "رفع التشريع" : "Upload Legislation"}
                  </>
                )}
              </button>
            </div>

          </form>

          {/* ── Conflict Analysis Result Box ──────────────────────────────── */}
          {analysisState !== "idle" && (
            <ConflictResultBox state={analysisState} isRtl={isRtl} />
          )}
        </div>
      </div>

      {toast && <Toast message={toast} onClose={() => setToast(null)} />}
    </>
  );
}

// ─── Conflict Result Box ─────────────────────────────────────────────────────────────────────
function ConflictResultBox({
  state,
  isRtl,
}: {
  state: AnalysisState;
  isRtl: boolean;
}) {
  if (state === "idle") return null;

  /* ─── State: Analyzing ───────────────────────────────────────────────────────── */
  if (state === "analyzing") {
    return (
      <div className="flex animate-pulse items-center gap-3 rounded-xl border border-border bg-surface-subtle px-5 py-4 text-sm text-slate-500">
        <Loader2 className="h-5 w-5 shrink-0 animate-spin text-brand-600" aria-hidden="true" />
        <span>
          {isRtl
            ? "جارٍ تحليل التشريع للتعارضات القانونية…"
            : "Analysing for legal conflicts with existing legislation…"}
        </span>
      </div>
    );
  }

  /* ─── State A: Conflicts Found — Red Warning ─────────────────────────────── */
  if (state === "conflicts_found") {
    return (
      <div className="overflow-hidden rounded-xl border border-red-200 bg-red-50">
        {/* Header */}
        <div className="flex items-center gap-3 border-b border-red-200 bg-red-100/60 px-5 py-3">
          <AlertTriangle className="h-5 w-5 shrink-0 text-red-600" aria-hidden="true" />
          <div className="min-w-0">
            <p className="text-sm font-bold text-red-800">
              {isRtl
                ? "نتيجة تحليل التعارض القانوني"
                : "Legal Conflict Analysis Result"}
            </p>
            <p className="text-xs text-red-600/80">
              {isRtl ? "تم اكتشاف تعارضات قانونية محتملة" : "Potential legal conflicts detected"}
            </p>
          </div>
          <span className="ms-auto shrink-0 rounded-full bg-red-600 px-2.5 py-0.5 text-[10px] font-bold text-white">
            {MOCK_CONFLICT_ITEMS.length} {isRtl ? "تعارض" : "conflicts"}
          </span>
        </div>

        {/* Body */}
        <div className="space-y-3 px-5 py-4">
          <p className="text-sm font-semibold text-red-800">
            {isRtl
              ? "تم اكتشاف تعارضات قانونية محتملة مع التشريعات التالية:"
              : "Potential conflicts detected with the following legislation:"}
          </p>
          <ul className="space-y-2">
            {MOCK_CONFLICT_ITEMS.map((item, i) => (
              <li
                key={i}
                className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-white/70 p-3"
              >
                <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-red-600 text-[10px] font-bold text-white">
                  {i + 1}
                </span>
                <div className="min-w-0">
                  <p className="text-xs font-bold text-red-800">{item.law}</p>
                  <p className="text-[11px] font-semibold text-red-700">{item.article}</p>
                  <p className="mt-0.5 text-[11px] text-red-600/80">{item.summary}</p>
                </div>
              </li>
            ))}
          </ul>
          <p className="border-t border-red-200 pt-3 text-xs text-red-500/80">
            {isRtl
              ? "⚠ يُنصح بمراجعة هذه التعارضات مع لجنة انسجام السياسات قبل المتابعة."
              : "⚠ Recommended to review with the Policy Harmonization Committee before proceeding."}
          </p>
        </div>
      </div>
    );
  }

  /* ─── State B: No Conflicts — Green Success ───────────────────────────────── */
  return (
    <div className="overflow-hidden rounded-xl border border-emerald-200 bg-emerald-50">
      {/* Header */}
      <div className="flex items-center gap-3 border-b border-emerald-200 bg-emerald-100/60 px-5 py-3">
        <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-600" aria-hidden="true" />
        <div className="min-w-0">
          <p className="text-sm font-bold text-emerald-800">
            {isRtl
              ? "نتيجة تحليل التعارض القانوني"
              : "Legal Conflict Analysis Result"}
          </p>
          <p className="text-xs text-emerald-600/80">
            {isRtl ? "اكتمل التحليل بنجاح" : "Analysis completed successfully"}
          </p>
        </div>
        <span className="ms-auto shrink-0 rounded-full bg-emerald-600 px-2.5 py-0.5 text-[10px] font-bold text-white">
          {isRtl ? "مطابق" : "Clear"}
        </span>
      </div>

      {/* Body */}
      <div className="flex items-start gap-4 px-5 py-4">
        <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-emerald-100 ring-4 ring-emerald-200/60">
          <CheckCircle2 className="h-6 w-6 text-emerald-600" aria-hidden="true" />
        </div>
        <div>
          <p className="text-sm font-semibold text-emerald-800">
            {isRtl
              ? "لا توجد تعارضات قانونية مكتشفة لهذا المشروع مع التشريعات الحالية."
              : "No legal conflicts detected for this project with existing legislation."}
          </p>
          <p className="mt-1 text-xs text-emerald-600/80">
            {isRtl
              ? "المشروع جاهز للمراجعة والرفع النهائي."
              : "The project is ready for review and final submission."}
          </p>
        </div>
      </div>
    </div>
  );
}


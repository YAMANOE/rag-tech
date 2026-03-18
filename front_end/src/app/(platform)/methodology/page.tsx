"use client";

import ProtectedRoute from "@/components/auth/ProtectedRoute";
import { useAuth } from "@/contexts/AuthContext";
import VerificationBadge from "@/components/legal-intelligence/VerificationBadge";

export default function MethodologyPage() {
  const { user } = useAuth();
  const isRtl = user?.preferredLang === "ar";

  return (
    <ProtectedRoute requiredPermissions={["regulation.read"]}>
      <div className="space-y-6">
        <div>
          <h1 className="page-title">{isRtl ? "حول المنصة والمنهجية" : "About the Platform & Methodology"}</h1>
          <p className="page-subtitle">
            {isRtl
              ? "منصة تشريعية تعتمد على الأدلة لاستكشاف القوانين، المواد، العلاقات، والسجل الزمني."
              : "An evidence-aware legislative platform for law exploration, article search, relations, and legal history."}
          </p>
        </div>

        <section className="rounded-xl border border-border bg-surface p-5 shadow-card">
          <h2 className="text-sm font-semibold text-slate-900">{isRtl ? "ماذا تفعل المنصة الآن" : "What the Platform Does Today"}</h2>
          <ul className="mt-3 list-disc space-y-1 ps-5 text-sm text-slate-700">
            <li>{isRtl ? "حل اسم القانون أو المعرّف الرسمي إلى سجل تشريعي فعلي" : "Resolve law title or identifier to a real legislation record"}</li>
            <li>{isRtl ? "بحث على مستوى المادة/النص داخل القوانين" : "Article-level search inside legal texts"}</li>
            <li>{isRtl ? "عرض زمني للإصدارات والأحداث القانونية المرتبطة" : "Timeline of versions and related legal events"}</li>
            <li>{isRtl ? "مقارنة الإصدارات وتتبع تغييرات المواد عند توفر البيانات" : "Version comparison and article-change tracking where data exists"}</li>
            <li>{isRtl ? "إظهار علاقات القوانين (تعديل/إلغاء/استبدال/ارتباط)" : "Show law relationships (amend/repeal/replace/related)"}</li>
          </ul>
        </section>

        <section className="rounded-xl border border-border bg-surface p-5 shadow-card">
          <h2 className="text-sm font-semibold text-slate-900">{isRtl ? "ما الذي لا تدّعيه المنصة" : "What the Platform Does Not Claim"}</h2>
          <ul className="mt-3 list-disc space-y-1 ps-5 text-sm text-slate-700">
            <li>{isRtl ? "ليست تكاملاً قضائياً كاملاً" : "Not a full judicial integration system"}</li>
            <li>{isRtl ? "ليست قياساً لحظياً كاملاً للأثر التنظيمي التشغيلي" : "Not a full real-time operational impact measurement system"}</li>
            <li>{isRtl ? "ليست بديلاً عن التفسير القانوني الرسمي أو الفتوى المختصة" : "Not a substitute for official legal interpretation"}</li>
          </ul>
        </section>

        <section className="rounded-xl border border-border bg-surface p-5 shadow-card">
          <h2 className="text-sm font-semibold text-slate-900">{isRtl ? "مستويات التحقق" : "Verification Levels"}</h2>
          <div className="mt-3 flex flex-wrap gap-2">
            <VerificationBadge level="verified" isRtl={isRtl} />
            <VerificationBadge level="inferred" isRtl={isRtl} />
            <VerificationBadge level="generated" isRtl={isRtl} />
            <VerificationBadge level="unavailable" isRtl={isRtl} />
          </div>
          <ul className="mt-3 list-disc space-y-1 ps-5 text-sm text-slate-700">
            <li>{isRtl ? "موثق: مدعوم مباشرة بمصدر قانوني مخزّن" : "Verified: directly backed by stored legal source data"}</li>
            <li>{isRtl ? "مستنتج: استدلال منطقي من بيانات قانونية متاحة" : "Inferred: deterministic reasoning from available legal data"}</li>
            <li>{isRtl ? "مولد: دعم لغوي/صياغي مساعد وليس حقيقة قانونية مستقلة" : "Generated: language support, not independent legal fact"}</li>
            <li>{isRtl ? "غير متوفر: لا توجد بيانات موثقة كافية لهذا الحقل حالياً" : "Unavailable: no sufficient verified data for this field yet"}</li>
          </ul>
        </section>
      </div>
    </ProtectedRoute>
  );
}

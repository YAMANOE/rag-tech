"use client";

import { MetricCard, SectionCard } from "@/components/legal-intelligence/ResultBlocks";
import VerificationBadge, { type VerificationLevel } from "@/components/legal-intelligence/VerificationBadge";
import { asString, formatIsoDate, formatVerifiedNumber } from "@/lib/legalIntelligence";

interface LawSummaryCardProps {
  isRtl: boolean;
  locale: string;
  title: unknown;
  docSlug: unknown;
  issuanceDate: unknown;
  effectiveStatus: unknown;
  versionCount: unknown;
  relatedLawsCount: unknown;
  articleCount?: unknown;
  verification?: VerificationLevel;
}

export default function LawSummaryCard(props: LawSummaryCardProps) {
  const {
    isRtl,
    locale,
    title,
    docSlug,
    issuanceDate,
    effectiveStatus,
    versionCount,
    relatedLawsCount,
    articleCount,
    verification = "verified",
  } = props;

  return (
    <SectionCard
      title={isRtl ? "بطاقة ملخص القانون" : "Law Summary Card"}
      subtitle={asString(title, asString(docSlug, ""))}
    >
      <div className="mb-3">
        <VerificationBadge level={verification} isRtl={isRtl} />
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard
          label={isRtl ? "المعرّف" : "Identifier"}
          value={asString(docSlug, "—")}
        />
        <MetricCard
          label={isRtl ? "تاريخ الإصدار/النشر" : "Issuance Date"}
          value={formatIsoDate(issuanceDate, locale)}
        />
        <MetricCard
          label={isRtl ? "الحالة القانونية" : "Legal Status"}
          value={asString(effectiveStatus, "unclear")}
        />
        <MetricCard
          label={isRtl ? "الإصدارات" : "Versions"}
          value={formatVerifiedNumber(versionCount, locale, isRtl ? "غير متوفر" : "N/A")}
        />
        <MetricCard
          label={isRtl ? "القوانين المرتبطة" : "Related Laws"}
          value={formatVerifiedNumber(relatedLawsCount, locale, isRtl ? "غير متوفر" : "N/A")}
        />
        {articleCount !== undefined ? (
          <MetricCard
            label={isRtl ? "عدد المواد" : "Articles"}
            value={formatVerifiedNumber(articleCount, locale, isRtl ? "غير متوفر" : "N/A")}
          />
        ) : null}
      </div>
    </SectionCard>
  );
}

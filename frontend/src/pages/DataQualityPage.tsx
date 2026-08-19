import { useEffect, useState } from "react";
import { api, QualityReport } from "../services/api";
import { Card, StatusBadge, LoadingSpinner, ErrorBanner, PageHeader } from "../components/ui";

export default function DataQualityPage() {
  const [reports, setReports] = useState<QualityReport[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.qualityDashboard()
      .then((r) => setReports(r.reports))
      .catch((e) => setError(String(e)));
  }, []);

  if (error) return <div className="p-8"><ErrorBanner message={error} /></div>;
  if (!reports.length) return <div className="p-8"><LoadingSpinner label="Running live data quality checks..." /></div>;

  return (
    <div className="p-8">
      <PageHeader
        title="Data Quality"
        subtitle="Every check below is computed live against the warehouse — nulls, duplicates, schema drift, and referential integrity."
      />

      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        {reports.map((report) => (
          <Card key={report.table}>
            <div className="mb-4 flex items-center justify-between">
              <h3 className="font-semibold text-white">{report.table}</h3>
              <span className={`text-2xl font-bold ${
                (report.overall_score ?? 0) >= 90 ? "text-emerald-400" :
                (report.overall_score ?? 0) >= 70 ? "text-amber-400" : "text-red-400"
              }`}>
                {report.overall_score}%
              </span>
            </div>
            <div className="space-y-2">
              {report.checks.map((c) => (
                <div key={c.check} className="flex items-center justify-between border-b border-slate-800 pb-2 text-sm last:border-0">
                  <div>
                    <p className="text-slate-300">{c.check.replace(/_/g, " ")}</p>
                    <p className="text-xs text-slate-500">{c.detail}</p>
                  </div>
                  <StatusBadge status={c.status} />
                </div>
              ))}
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}

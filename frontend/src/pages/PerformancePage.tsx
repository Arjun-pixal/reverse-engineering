import { useState } from "react";
import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  Download,
  Gauge,
  Network,
  ShieldAlert,
  Wrench,
} from "lucide-react";
import { downloadReport, getLatestAnalysis } from "@/api/analysis";
import { AnalysisEmptyState } from "@/components/analysis/AnalysisEmptyState";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

function priorityBadgeVariant(priority: string) {
  if (priority.startsWith("P0")) return "destructive" as const;
  if (priority.startsWith("P1")) return "warning" as const;
  if (priority.startsWith("P2")) return "default" as const;
  return "secondary" as const;
}

export function PerformancePage() {
  const { projectId = "" } = useParams();
  const [downloading, setDownloading] = useState(false);

  const query = useQuery({
    queryKey: ["analysis-latest", projectId],
    queryFn: () => getLatestAnalysis(projectId),
    retry: false,
  });

  if (query.isLoading) return <Skeleton className="h-72 w-full" />;
  if (query.isError || !query.data) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold tracking-tight">Lag, Unwanted APIs & Fix Plan</h1>
        <AnalysisEmptyState
          projectId={projectId}
          title="No performance diagnostics yet"
          description="Run Full Static Analysis on your APK to detect UI/tab-switch lag indicators, third-party/unwanted host calls, app holes, and generate a prioritized fix plan."
        />
      </div>
    );
  }

  const findings = query.data.performance_findings ?? [];
  const diag = query.data.diagnostics ?? null;

  async function handleDownloadFixPlan() {
    setDownloading(true);
    try {
      await downloadReport(projectId, "fix-plan");
    } finally {
      setDownloading(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Lag, Unwanted APIs & Fix Plan</h1>
          <p className="text-sm text-muted-foreground">
            Static diagnosis to help reduce phone pressure, slow tab switching, unwanted network calls, and app holes.
          </p>
        </div>
        {diag && (
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={downloading}
              onClick={() => void handleDownloadFixPlan()}
            >
              <Download className="h-4 w-4" />
              Download Fix Plan (JSON)
            </Button>
            <Button
              size="sm"
              onClick={() => void downloadReport(projectId, "pdf")}
            >
              <Download className="h-4 w-4" />
              Download PDF Report
            </Button>
          </div>
        )}
      </div>

      <Alert variant="warning" className="text-xs">
        <strong>Important limitation:</strong> Static APK inspection cannot directly measure live millisecond tab-switch lag or exact runtime API call counts on your phone. Use the findings below together with Android Studio CPU Profiler and Network Inspector to confirm exact runtime bottlenecks.
      </Alert>

      {diag ? (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card>
              <CardContent className="p-4">
                <p className="text-xs text-muted-foreground">Static Pressure Level</p>
                <div className="mt-1.5 flex items-center gap-2">
                  <Badge
                    variant={
                      diag.static_pressure_level === "High"
                        ? "destructive"
                        : diag.static_pressure_level === "Medium"
                        ? "warning"
                        : "success"
                    }
                  >
                    {diag.static_pressure_level}
                  </Badge>
                </div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4">
                <p className="text-xs text-muted-foreground">Tab/UI Lag Indicators</p>
                <p className="mt-1 text-2xl font-semibold">{diag.summary.lag_indicators_count}</p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4">
                <p className="text-xs text-muted-foreground">3rd-Party / Tracker Hosts</p>
                <p className="mt-1 text-2xl font-semibold">{diag.summary.unwanted_or_third_party_hosts}</p>
                <p className="text-[11px] text-muted-foreground">
                  of {diag.summary.total_unique_hosts} unique host(s)
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4">
                <p className="text-xs text-muted-foreground">App Holes / Heavy SDKs</p>
                <p className="mt-1 text-2xl font-semibold">
                  {diag.summary.app_holes_count} / {diag.summary.heavy_startup_sdks_count}
                </p>
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Wrench className="h-4 w-4 text-primary" />
                Prioritized Fix Plan ({diag.fix_plan.length} actions)
              </CardTitle>
              <CardDescription>
                Step-by-step recommendations ordered from highest impact (P0) to device profiling verification (P3).
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {diag.fix_plan.map((item, idx) => (
                <div key={idx} className="rounded-lg border border-border bg-muted/20 p-4 space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-sm font-semibold">{item.issue}</p>
                    <div className="flex items-center gap-2">
                      <Badge variant={priorityBadgeVariant(item.priority)}>{item.priority}</Badge>
                      <Badge variant="outline">{item.area}</Badge>
                    </div>
                  </div>
                  <p className="text-xs text-muted-foreground">{item.why_it_matters}</p>
                  <p className="font-mono text-[11px] text-muted-foreground">
                    Evidence: {item.evidence}
                  </p>
                  <div className="space-y-1 pt-1">
                    <p className="text-xs font-medium">What to do to fix it:</p>
                    <ul className="list-disc space-y-1 pl-5 text-xs">
                      {item.fix_steps.map((step, si) => (
                        <li key={si}>{step}</li>
                      ))}
                    </ul>
                  </div>
                  <p className="pt-1 text-[11px] text-primary">
                    Verify with: {item.verify_with}
                  </p>
                </div>
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Network className="h-4 w-4 text-primary" />
                Unwanted & Third-Party API Host Audit ({diag.network_audit.length})
              </CardTitle>
              <CardDescription>
                Hosts extracted statically from the APK (never contacted). Analytics, ads, and monitoring hosts are flagged for tab-switch call frequency review.
              </CardDescription>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              {diag.network_audit.length === 0 ? (
                <p className="py-6 text-center text-sm text-muted-foreground">
                  No external API or tracker hosts were found statically in this APK.
                </p>
              ) : (
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-border text-muted-foreground">
                      <th className="pb-2 pr-4 font-medium">Host</th>
                      <th className="pb-2 pr-4 font-medium">Category</th>
                      <th className="pb-2 pr-4 font-medium">Refs</th>
                      <th className="pb-2 pr-4 font-medium">Flags</th>
                      <th className="pb-2 font-medium">Recommendation</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {diag.network_audit.map((item) => (
                      <tr key={item.host}>
                        <td className="py-2.5 pr-4 font-mono text-[11px] font-medium">{item.host}</td>
                        <td className="py-2.5 pr-4">{item.category}</td>
                        <td className="py-2.5 pr-4 font-mono">{item.reference_count}</td>
                        <td className="py-2.5 pr-4 space-x-1">
                          {item.is_potential_unwanted_call && (
                            <Badge variant="warning">3rd-Party Call</Badge>
                          )}
                          {item.uses_cleartext_http && (
                            <Badge variant="destructive">HTTP</Badge>
                          )}
                        </td>
                        <td className="max-w-sm py-2.5 text-muted-foreground">{item.recommendation}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Activity className="h-4 w-4 text-primary" />
                UI & Tab-Switch Lag Indicators ({diag.lag_indicators.length})
              </CardTitle>
              <CardDescription>Bytecode and manifest markers linked to main-thread stalls or memory pressure.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {diag.lag_indicators.length === 0 ? (
                <p className="py-4 text-sm text-muted-foreground">
                  No static main-thread lag bytecode markers were matched. Use Android Studio CPU Profiler on a device to check custom app logic.
                </p>
              ) : (
                diag.lag_indicators.map((lag) => (
                  <div key={lag.id} className="rounded-md border border-border p-3.5 text-xs space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold">{lag.title}</span>
                      <Badge variant={lag.severity === "high" ? "destructive" : "warning"}>
                        {lag.severity.toUpperCase()}
                      </Badge>
                    </div>
                    <p className="font-mono text-[11px] text-muted-foreground">{lag.evidence}</p>
                    <p>{lag.why_it_matters}</p>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </>
      ) : (
        <Alert variant="info" className="flex items-center gap-2 text-xs">
          <ShieldAlert className="h-4 w-4 shrink-0" />
          <span>
            This project was analyzed before deep lag diagnostics were added. Click <strong>Run Full Static Analysis</strong> on the Overview page to populate the Fix Plan and Unwanted API Audit.
          </span>
        </Alert>
      )}

      <div className="space-y-3">
        <h2 className="text-base font-semibold">Packaging Footprint Indicators</h2>
        {findings.map((f) => (
          <Card key={f.id}>
            <CardHeader className="pb-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <CardTitle className="flex items-center gap-2 text-sm">
                  <Gauge className="h-4 w-4 text-primary" />
                  {f.title}
                </CardTitle>
                <Badge variant={f.impact === "medium" ? "warning" : "secondary"}>
                  {f.impact.toUpperCase()} INDICATOR
                </Badge>
              </div>
            </CardHeader>
            <CardContent className="space-y-1.5 text-xs">
              <p>
                <span className="font-semibold text-muted-foreground">Evidence: </span>
                <span className="font-mono">{f.evidence}</span>
              </p>
              <p>
                <span className="font-semibold text-muted-foreground">Recommendation: </span>
                <span>{f.recommendation}</span>
              </p>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}

import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ShieldAlert } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { getLatestAnalysis } from "@/api/analysis";
import { AnalysisEmptyState } from "@/components/analysis/AnalysisEmptyState";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

const SEVERITY_COLORS: Record<string, string> = {
  high: "#ef4444",
  medium: "#f59e0b",
  low: "#3b82f6",
  info: "#64748b",
};

export function SecurityPage() {
  const { projectId = "" } = useParams();
  const query = useQuery({
    queryKey: ["analysis-latest", projectId],
    queryFn: () => getLatestAnalysis(projectId),
    retry: false,
  });

  if (query.isLoading) return <Skeleton className="h-72 w-full" />;
  if (query.isError || !query.data) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold tracking-tight">Security Analysis</h1>
        <AnalysisEmptyState
          projectId={projectId}
          title="No security observations yet"
          description="Run static analysis to inspect defensive configuration checks, exposed component flags, and redacted secret pattern matches."
        />
      </div>
    );
  }

  const findings = query.data.security_findings ?? [];
  const counts = ["high", "medium", "low", "info"].map((sev) => ({
    severity: sev.toUpperCase(),
    key: sev,
    count: findings.filter((f) => f.severity === sev).length,
  }));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Security Observations</h1>
        <p className="text-sm text-muted-foreground">
          Defensive static security indicators. Potential secrets are always redacted before display or export.
        </p>
      </div>

      <Alert variant="info" className="text-xs">
        These observations come from static manifest, URL string, and pattern inspection only. They do not constitute penetration testing or confirm exploitability.
      </Alert>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-primary" />
            Findings by Severity ({findings.length})
          </CardTitle>
          <CardDescription>Summary count across defensive static checks.</CardDescription>
        </CardHeader>
        <CardContent className="h-56">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={counts}>
              <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
              <XAxis dataKey="severity" tick={{ fontSize: 11 }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
              <Tooltip />
              <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                {counts.map((entry) => (
                  <Cell key={entry.key} fill={SEVERITY_COLORS[entry.key]} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>

      <div className="space-y-3">
        {findings.length === 0 ? (
          <Card className="p-8 text-center text-sm text-muted-foreground">
            No defensive security warnings were triggered by the built-in static checks.
          </Card>
        ) : (
          findings.map((f) => (
            <Card key={f.id}>
              <CardHeader className="pb-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <CardTitle className="text-sm">{f.title}</CardTitle>
                  <div className="flex items-center gap-2">
                    <Badge
                      variant={
                        f.severity === "high"
                          ? "destructive"
                          : f.severity === "medium"
                          ? "warning"
                          : "secondary"
                      }
                    >
                      {f.severity.toUpperCase()}
                    </Badge>
                    <Badge variant="outline">Confidence: {f.confidence}</Badge>
                  </div>
                </div>
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                <p>
                  <span className="font-semibold text-muted-foreground">Evidence: </span>
                  <span className="font-mono">{f.evidence}</span>
                </p>
                <p>
                  <span className="font-semibold text-muted-foreground">Remediation: </span>
                  <span>{f.remediation}</span>
                </p>
              </CardContent>
            </Card>
          ))
        )}
      </div>
    </div>
  );
}

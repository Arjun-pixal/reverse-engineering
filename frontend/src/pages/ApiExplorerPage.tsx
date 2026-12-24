import { useState } from "react";
import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Search, ShieldAlert, Webhook } from "lucide-react";
import { getLatestAnalysis } from "@/api/analysis";
import { AnalysisEmptyState } from "@/components/analysis/AnalysisEmptyState";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";

export function ApiExplorerPage() {
  const { projectId = "" } = useParams();
  const [filter, setFilter] = useState("");
  const [schemeFilter, setSchemeFilter] = useState<"all" | "https" | "http">("all");

  const query = useQuery({
    queryKey: ["analysis-latest", projectId],
    queryFn: () => getLatestAnalysis(projectId),
    retry: false,
  });

  if (query.isLoading) return <Skeleton className="h-72 w-full" />;
  if (query.isError || !query.data) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold tracking-tight">API Explorer</h1>
        <AnalysisEmptyState
          projectId={projectId}
          title="No API references scanned yet"
          description="Run static analysis to inspect visible URL and endpoint string references extracted from the APK."
        />
      </div>
    );
  }

  const refs = query.data.api_references ?? [];
  const filtered = refs.filter((r) => {
    const matchText =
      r.url.toLowerCase().includes(filter.toLowerCase()) ||
      r.source_file.toLowerCase().includes(filter.toLowerCase());
    const matchScheme = schemeFilter === "all" || r.scheme === schemeFilter;
    return matchText && matchScheme;
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">API Explorer</h1>
        <p className="text-sm text-muted-foreground">
          Static URL and endpoint string references extracted from authorized APK inspection.
        </p>
      </div>

      <Alert variant="warning" className="flex items-start gap-2 text-xs">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" />
        <span>
          Reverse AI Studio <strong>never contacts</strong> discovered endpoints and never uses embedded credentials. Sensitive query parameters are automatically masked.
        </span>
      </Alert>

      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-4">
          <div>
            <CardTitle className="flex items-center gap-2">
              <Webhook className="h-4 w-4 text-primary" />
              Discovered References ({refs.length})
            </CardTitle>
            <CardDescription>Showing {filtered.length} matching item(s)</CardDescription>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex rounded-md border border-border p-0.5 text-xs">
              {(["all", "https", "http"] as const).map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => setSchemeFilter(s)}
                  className={`rounded px-2.5 py-1 uppercase ${
                    schemeFilter === s ? "bg-primary text-primary-foreground" : "text-muted-foreground"
                  }`}
                >
                  {s}
                </button>
              ))}
            </div>
            <div className="relative w-60">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground" />
              <Input
                className="h-8 pl-8 text-xs"
                placeholder="Filter URL or source file..."
                value={filter}
                onChange={(e) => setFilter(e.target.value)}
              />
            </div>
          </div>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          {filtered.length === 0 ? (
            <p className="py-8 text-center text-sm text-muted-foreground">
              No URL references match the current filter.
            </p>
          ) : (
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-border text-muted-foreground">
                  <th className="pb-2 pr-4 font-medium">Scheme</th>
                  <th className="pb-2 pr-4 font-medium">Reference URL (Masked)</th>
                  <th className="pb-2 pr-4 font-medium">Source File</th>
                  <th className="pb-2 font-medium">Confidence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {filtered.map((item, idx) => (
                  <tr key={`${item.url}-${idx}`}>
                    <td className="py-2.5 pr-4">
                      <Badge variant={item.scheme === "https" ? "success" : "warning"}>
                        {item.scheme.toUpperCase()}
                      </Badge>
                    </td>
                    <td className="max-w-md break-all py-2.5 pr-4 font-mono text-[11px]">
                      {item.url}
                      {item.sensitive_masked && (
                        <Badge variant="destructive" className="ml-2 text-[10px]">
                          Masked
                        </Badge>
                      )}
                    </td>
                    <td className="py-2.5 pr-4 font-mono text-muted-foreground">{item.source_file}</td>
                    <td className="py-2.5">
                      <Badge variant="outline">{item.confidence}</Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

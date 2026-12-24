import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { FolderArchive } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { getLatestAnalysis } from "@/api/analysis";
import { AnalysisEmptyState } from "@/components/analysis/AnalysisEmptyState";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { formatBytes } from "@/lib/utils";

export function ResourcesPage() {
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
        <h1 className="text-2xl font-semibold tracking-tight">Resources</h1>
        <AnalysisEmptyState
          projectId={projectId}
          title="No resource inventory available"
          description="Run static analysis to inspect APK composition, category sizes, and largest archive entries."
        />
      </div>
    );
  }

  const summary = query.data.resources_summary;
  const chartData = (summary.categories ?? []).map((c) => ({
    name: c.name,
    sizeMB: Number((c.size_bytes / (1024 * 1024)).toFixed(2)),
    files: c.file_count,
  }));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Resources & Composition</h1>
        <p className="text-sm text-muted-foreground">
          {summary.total_entries.toLocaleString()} total archive entries ({formatBytes(summary.total_uncompressed_bytes)} uncompressed).
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <FolderArchive className="h-4 w-4 text-primary" />
            Uncompressed Size by Category (MB)
          </CardTitle>
          <CardDescription>Real archive composition computed from ZIP headers.</CardDescription>
        </CardHeader>
        <CardContent className="h-72">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 8, right: 16, left: 0, bottom: 20 }}>
              <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
              <XAxis dataKey="name" tick={{ fontSize: 11 }} interval={0} angle={-15} textAnchor="end" />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Bar dataKey="sizeMB" name="Size (MB)" fill="#3b82f6" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Largest Archive Entries</CardTitle>
          <CardDescription>Top 15 largest files by uncompressed byte size.</CardDescription>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-border text-muted-foreground">
                <th className="pb-2 pr-4 font-medium">Path</th>
                <th className="pb-2 pr-4 font-medium">Category</th>
                <th className="pb-2 text-right font-medium">Uncompressed Size</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {(summary.largest_files ?? []).map((f) => (
                <tr key={f.path}>
                  <td className="py-2 pr-4 font-mono text-[11px]">{f.path}</td>
                  <td className="py-2 pr-4 text-muted-foreground">{f.category}</td>
                  <td className="py-2 text-right font-mono">{formatBytes(f.size_bytes)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}

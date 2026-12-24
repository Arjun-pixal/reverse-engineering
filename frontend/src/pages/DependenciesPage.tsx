import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Layers, PackageCheck } from "lucide-react";
import { getLatestAnalysis } from "@/api/analysis";
import { AnalysisEmptyState } from "@/components/analysis/AnalysisEmptyState";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

export function DependenciesPage() {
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
        <h1 className="text-2xl font-semibold tracking-tight">Frameworks & Dependencies</h1>
        <AnalysisEmptyState
          projectId={projectId}
          title="No technology detection results yet"
          description="Run static analysis to detect frameworks (Flutter, React Native, Kotlin, Java, Unity, Ionic, Cordova) and third-party SDKs."
        />
      </div>
    );
  }

  const { frameworks, dependencies } = query.data;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Frameworks & Dependencies</h1>
        <p className="text-sm text-muted-foreground">
          Multi-signal technology detection backed by concrete archive, native library, and DEX evidence.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Layers className="h-4 w-4 text-primary" />
            Detected Frameworks & Runtimes ({frameworks.length})
          </CardTitle>
          <CardDescription>Confidence reflects the strength of matched static signatures.</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 md:grid-cols-2">
          {frameworks.length === 0 ? (
            <p className="text-sm text-muted-foreground">No framework markers detected.</p>
          ) : (
            frameworks.map((fw) => (
              <div key={fw.name} className="rounded-md border border-border bg-muted/25 p-4 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <p className="font-semibold">{fw.name}</p>
                    <p className="text-xs text-muted-foreground">{fw.category}</p>
                  </div>
                  <Badge variant={fw.confidence >= 70 ? "success" : "secondary"}>
                    {fw.confidence}% confidence
                  </Badge>
                </div>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-secondary">
                  <div className="h-full bg-primary" style={{ width: `${fw.confidence}%` }} />
                </div>
                <ul className="list-disc space-y-0.5 pl-4 text-xs text-muted-foreground">
                  {fw.evidence.map((ev, i) => (
                    <li key={i} className="font-mono text-[11px]">{ev}</li>
                  ))}
                </ul>
              </div>
            ))
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <PackageCheck className="h-4 w-4 text-primary" />
            Detected Libraries & SDKs ({dependencies.length})
          </CardTitle>
          <CardDescription>Matched via META-INF version markers, DEX descriptors, and native libraries.</CardDescription>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          {dependencies.length === 0 ? (
            <p className="py-6 text-center text-sm text-muted-foreground">
              No known third-party SDK markers were matched in this APK.
            </p>
          ) : (
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-border text-muted-foreground">
                  <th className="pb-2 pr-4 font-medium">Library / SDK</th>
                  <th className="pb-2 pr-4 font-medium">Category</th>
                  <th className="pb-2 pr-4 font-medium">Version</th>
                  <th className="pb-2 font-medium">Evidence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {dependencies.map((dep) => (
                  <tr key={dep.name}>
                    <td className="py-2 pr-4 font-medium">{dep.name}</td>
                    <td className="py-2 pr-4 text-muted-foreground">{dep.category}</td>
                    <td className="py-2 pr-4 font-mono">{dep.version || "—"}</td>
                    <td className="py-2 font-mono text-[11px] text-muted-foreground">{dep.evidence}</td>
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

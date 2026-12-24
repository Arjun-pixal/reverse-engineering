import { useMemo } from "react";
import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import ReactFlow, {
  Background,
  Controls,
  MiniMap,
  type Edge,
  type Node,
} from "reactflow";
import "reactflow/dist/style.css";
import { Network } from "lucide-react";
import { getLatestAnalysis } from "@/api/analysis";
import { getProject } from "@/api/projects";
import { AnalysisEmptyState } from "@/components/analysis/AnalysisEmptyState";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

export function ArchitecturePage() {
  const { projectId = "" } = useParams();

  const projectQuery = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => getProject(projectId),
    enabled: Boolean(projectId),
  });
  const analysisQuery = useQuery({
    queryKey: ["analysis-latest", projectId],
    queryFn: () => getLatestAnalysis(projectId),
    retry: false,
  });

  const { nodes, edges } = useMemo(() => {
    const result = analysisQuery.data;
    const meta = projectQuery.data?.latest_metadata;
    if (!result) return { nodes: [] as Node[], edges: [] as Edge[] };

    const builtNodes: Node[] = [];
    const builtEdges: Edge[] = [];
    const rootId = "app-root";

    builtNodes.push({
      id: rootId,
      position: { x: 340, y: 20 },
      data: { label: meta?.package_name || projectQuery.data?.name || "Android Application" },
      style: {
        background: "#2563eb",
        color: "#ffffff",
        border: "none",
        borderRadius: 8,
        padding: 10,
        fontWeight: 600,
        fontSize: 12,
        width: 240,
        textAlign: "center",
      },
    });

    const groups: {
      key: string;
      title: string;
      items: string[];
      x: number;
      verified: boolean;
      color: string;
    }[] = [
      {
        key: "activities",
        title: `Activities (${result.components.activities?.length ?? 0})`,
        items: (result.components.activities ?? []).slice(0, 5).map((c) => c.name.split(".").pop() || c.name),
        x: 20,
        verified: true,
        color: "#0f766e",
      },
      {
        key: "services",
        title: `Services (${result.components.services?.length ?? 0})`,
        items: (result.components.services ?? []).slice(0, 5).map((c) => c.name.split(".").pop() || c.name),
        x: 250,
        verified: true,
        color: "#7c3aed",
      },
      {
        key: "frameworks",
        title: `Runtimes (${result.frameworks?.length ?? 0})`,
        items: (result.frameworks ?? []).slice(0, 5).map((f) => `${f.name} (${f.confidence}%)`),
        x: 480,
        verified: false,
        color: "#b45309",
      },
      {
        key: "deps",
        title: `SDKs & Storage (${result.dependencies?.length ?? 0})`,
        items: (result.dependencies ?? []).slice(0, 5).map((d) => d.name),
        x: 710,
        verified: false,
        color: "#475569",
      },
    ];

    for (const group of groups) {
      const groupId = `group-${group.key}`;
      builtNodes.push({
        id: groupId,
        position: { x: group.x, y: 140 },
        data: { label: `${group.title} [${group.verified ? "Verified" : "Inferred"}]` },
        style: {
          background: group.color,
          color: "#ffffff",
          borderRadius: 6,
          fontSize: 11,
          fontWeight: 600,
          width: 200,
          textAlign: "center",
        },
      });
      builtEdges.push({
        id: `e-${rootId}-${groupId}`,
        source: rootId,
        target: groupId,
        animated: !group.verified,
        style: {
          stroke: group.verified ? "#10b981" : "#f59e0b",
          strokeWidth: 2,
          strokeDasharray: group.verified ? undefined : "5 5",
        },
      });

      group.items.forEach((label, idx) => {
        const nodeId = `${group.key}-${idx}`;
        builtNodes.push({
          id: nodeId,
          position: { x: group.x, y: 230 + idx * 60 },
          data: { label },
          style: {
            background: "hsl(var(--card))",
            color: "hsl(var(--foreground))",
            border: "1px solid hsl(var(--border))",
            borderRadius: 6,
            fontSize: 11,
            width: 200,
          },
        });
        builtEdges.push({
          id: `e-${groupId}-${nodeId}`,
          source: groupId,
          target: nodeId,
          style: {
            stroke: group.verified ? "#10b981" : "#f59e0b",
            strokeDasharray: group.verified ? undefined : "4 4",
          },
        });
      });
    }

    return { nodes: builtNodes, edges: builtEdges };
  }, [analysisQuery.data, projectQuery.data]);

  if (analysisQuery.isLoading) return <Skeleton className="h-[520px] w-full" />;
  if (analysisQuery.isError || !analysisQuery.data) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold tracking-tight">Architecture</h1>
        <AnalysisEmptyState
          projectId={projectId}
          title="No architecture diagram available yet"
          description="Run static analysis to generate an interactive React Flow diagram of manifest components, frameworks, and SDK dependencies."
        />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Architecture Diagram</h1>
          <p className="text-sm text-muted-foreground">
            Interactive map separating verified manifest relationships from inferred static relationships.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant="success">Solid green = Verified (Manifest)</Badge>
          <Badge variant="warning">Dashed amber = Inferred (Signature)</Badge>
        </div>
      </div>

      <Card>
        <CardHeader className="py-3">
          <CardTitle className="flex items-center gap-2 text-sm">
            <Network className="h-4 w-4 text-primary" />
            Component & Dependency Graph
          </CardTitle>
          <CardDescription className="text-xs">
            Pan, zoom, and inspect nodes. Flags: {JSON.stringify(analysisQuery.data.components.application_flags || {})}
          </CardDescription>
        </CardHeader>
        <CardContent className="p-0">
          <div className="h-[540px] w-full border-t border-border">
            <ReactFlow nodes={nodes} edges={edges} fitView>
              <Background gap={16} size={1} />
              <Controls />
              <MiniMap />
            </ReactFlow>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

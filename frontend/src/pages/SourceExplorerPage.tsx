import { useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import Editor from "@monaco-editor/react";
import { ChevronDown, ChevronRight, FileCode2, Folder, Search, X } from "lucide-react";
import {
  getArchiveFileContent,
  listArchiveFiles,
  type ArchiveFileEntry,
} from "@/api/analysis";
import { AnalysisEmptyState } from "@/components/analysis/AnalysisEmptyState";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useThemeStore } from "@/store/themeStore";
import { cn, formatBytes } from "@/lib/utils";

interface TreeNode {
  name: string;
  fullPath: string;
  isDir: boolean;
  entry?: ArchiveFileEntry;
  children: Map<string, TreeNode>;
}

function buildTree(entries: ArchiveFileEntry[]): TreeNode {
  const root: TreeNode = { name: "", fullPath: "", isDir: true, children: new Map() };
  for (const entry of entries) {
    const parts = entry.path.split("/").filter(Boolean);
    let current = root;
    let built = "";
    for (let i = 0; i < parts.length; i++) {
      const part = parts[i];
      built = built ? `${built}/${part}` : part;
      const isLast = i === parts.length - 1;
      if (!current.children.has(part)) {
        current.children.set(part, {
          name: part,
          fullPath: built,
          isDir: !isLast,
          entry: isLast ? entry : undefined,
          children: new Map(),
        });
      }
      current = current.children.get(part)!;
    }
  }
  return root;
}

function originBadge(origin: string) {
  switch (origin) {
    case "original_resource":
      return <Badge variant="success">Original Resource</Badge>;
    case "binary_metadata":
      return <Badge variant="warning">Binary Metadata</Badge>;
    case "compiled_bytecode":
      return <Badge variant="secondary">Compiled Bytecode</Badge>;
    case "decompiled_approximation":
      return <Badge variant="default">Decompiled Approximation</Badge>;
    default:
      return <Badge variant="outline">Raw Asset</Badge>;
  }
}

function FileTreeItem({
  node,
  depth,
  selectedPath,
  onSelect,
}: {
  node: TreeNode;
  depth: number;
  selectedPath: string | null;
  onSelect: (path: string) => void;
}) {
  const [expanded, setExpanded] = useState(depth < 1);
  const children = Array.from(node.children.values()).sort((a, b) => {
    if (a.isDir !== b.isDir) return a.isDir ? -1 : 1;
    return a.name.localeCompare(b.name);
  });

  if (node.isDir) {
    return (
      <div>
        <button
          type="button"
          onClick={() => setExpanded((v) => !v)}
          className="flex w-full items-center gap-1 rounded px-2 py-1 text-left text-xs text-muted-foreground hover:bg-accent hover:text-foreground"
          style={{ paddingLeft: `${depth * 12 + 8}px` }}
        >
          {expanded ? <ChevronDown className="h-3.5 w-3.5 shrink-0" /> : <ChevronRight className="h-3.5 w-3.5 shrink-0" />}
          <Folder className="h-3.5 w-3.5 shrink-0 text-amber-500" />
          <span className="truncate">{node.name}</span>
        </button>
        {expanded &&
          children.map((child) => (
            <FileTreeItem
              key={child.fullPath}
              node={child}
              depth={depth + 1}
              selectedPath={selectedPath}
              onSelect={onSelect}
            />
          ))}
      </div>
    );
  }

  return (
    <button
      type="button"
      onClick={() => onSelect(node.fullPath)}
      className={cn(
        "flex w-full items-center justify-between gap-2 rounded px-2 py-1 text-left text-xs hover:bg-accent",
        selectedPath === node.fullPath
          ? "bg-primary/15 font-medium text-primary"
          : "text-foreground"
      )}
      style={{ paddingLeft: `${depth * 12 + 22}px` }}
    >
      <span className="flex min-w-0 items-center gap-1.5">
        <FileCode2 className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
        <span className="truncate">{node.name}</span>
      </span>
      {node.entry && (
        <span className="shrink-0 font-mono text-[10px] text-muted-foreground">
          {formatBytes(node.entry.size_bytes, 0)}
        </span>
      )}
    </button>
  );
}

export function SourceExplorerPage() {
  const { projectId = "" } = useParams();
  const theme = useThemeStore((s) => s.theme);
  const [search, setSearch] = useState("");
  const [tabs, setTabs] = useState<string[]>([]);
  const [activePath, setActivePath] = useState<string | null>(null);

  const filesQuery = useQuery({
    queryKey: ["analysis-files", projectId, search],
    queryFn: () => listArchiveFiles(projectId, search),
    enabled: Boolean(projectId),
  });

  const contentQuery = useQuery({
    queryKey: ["analysis-file-content", projectId, activePath],
    queryFn: () => getArchiveFileContent(projectId, activePath!),
    enabled: Boolean(projectId && activePath),
  });

  const tree = useMemo(
    () => buildTree(filesQuery.data?.files ?? []),
    [filesQuery.data?.files]
  );

  function openTab(path: string) {
    setTabs((prev) => (prev.includes(path) ? prev : [...prev, path].slice(-8)));
    setActivePath(path);
  }

  function closeTab(path: string) {
    setTabs((prev) => {
      const next = prev.filter((p) => p !== path);
      if (activePath === path) {
        setActivePath(next[next.length - 1] ?? null);
      }
      return next;
    });
  }

  if (filesQuery.isLoading) {
    return <Skeleton className="h-[520px] w-full" />;
  }

  if (!filesQuery.data || (filesQuery.data.files.length === 0 && !search)) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold tracking-tight">Source Explorer</h1>
        <AnalysisEmptyState
          projectId={projectId}
          title="No indexed APK archive yet"
          description="Run static analysis on your uploaded APK to explore its internal file tree and inspect read-only resources."
        />
      </div>
    );
  }

  const rootChildren = Array.from(tree.children.values()).sort((a, b) => {
    if (a.isDir !== b.isDir) return a.isDir ? -1 : 1;
    return a.name.localeCompare(b.name);
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Source Explorer</h1>
          <p className="text-sm text-muted-foreground">
            Read-only VS Code-inspired explorer for APK entries. Original resources and binary previews are clearly labeled.
          </p>
        </div>
        {!filesQuery.data.tools_used?.jadx && (
          <Badge variant="warning">JADX not installed — Archive/Hex preview mode</Badge>
        )}
      </div>

      <div className="grid h-[640px] grid-cols-1 overflow-hidden rounded-lg border border-border bg-card lg:grid-cols-12">
        <div className="flex flex-col border-b border-border lg:col-span-4 lg:border-b-0 lg:border-r">
          <div className="border-b border-border p-2.5">
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground" />
              <Input
                className="h-8 pl-8 text-xs"
                placeholder="Search archive files..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            {filesQuery.data.truncated && (
              <p className="mt-1.5 text-[10px] text-amber-500">
                Showing first 600 indexed entries.
              </p>
            )}
          </div>
          <div className="flex-1 overflow-y-auto py-1">
            {rootChildren.length === 0 ? (
              <p className="p-4 text-center text-xs text-muted-foreground">No files match "{search}".</p>
            ) : (
              rootChildren.map((node) => (
                <FileTreeItem
                  key={node.fullPath}
                  node={node}
                  depth={0}
                  selectedPath={activePath}
                  onSelect={openTab}
                />
              ))
            )}
          </div>
        </div>

        <div className="flex flex-col lg:col-span-8">
          <div className="flex min-h-[38px] items-center overflow-x-auto border-b border-border bg-muted/30">
            {tabs.length === 0 ? (
              <span className="px-3 text-xs text-muted-foreground">Select a file from the tree to inspect</span>
            ) : (
              tabs.map((tab) => {
                const name = tab.split("/").pop() || tab;
                const active = tab === activePath;
                return (
                  <div
                    key={tab}
                    className={cn(
                      "flex shrink-0 items-center gap-1.5 border-r border-border px-3 py-2 text-xs",
                      active ? "bg-card font-medium text-foreground" : "text-muted-foreground hover:bg-accent"
                    )}
                  >
                    <button type="button" onClick={() => setActivePath(tab)} className="max-w-[160px] truncate">
                      {name}
                    </button>
                    <button
                      type="button"
                      aria-label={`Close ${name}`}
                      onClick={() => closeTab(tab)}
                      className="rounded p-0.5 hover:bg-muted"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </div>
                );
              })
            )}
          </div>

          {activePath && contentQuery.data && (
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-muted/20 px-3 py-1.5 text-[11px]">
              <span className="truncate font-mono text-muted-foreground">{contentQuery.data.path}</span>
              <div className="flex items-center gap-2">
                {originBadge(contentQuery.data.origin)}
                <span className="text-muted-foreground">{formatBytes(contentQuery.data.size_bytes)}</span>
              </div>
            </div>
          )}

          {activePath && contentQuery.data?.note && (
            <Alert variant="info" className="rounded-none border-x-0 border-t-0 py-1.5 text-[11px]">
              {contentQuery.data.note}
              {contentQuery.data.truncated && " (Preview truncated for safety.)"}
            </Alert>
          )}

          <div className="flex-1 overflow-hidden">
            {!activePath ? (
              <div className="flex h-full items-center justify-center p-6 text-center text-sm text-muted-foreground">
                Pick any entry on the left to inspect its read-only text or hex/ASCII preview in Monaco Editor.
              </div>
            ) : contentQuery.isLoading ? (
              <Skeleton className="h-full w-full rounded-none" />
            ) : (
              <Editor
                height="100%"
                theme={theme === "dark" ? "vs-dark" : "light"}
                language={contentQuery.data?.language || "plaintext"}
                value={contentQuery.data?.content || ""}
                options={{
                  readOnly: true,
                  minimap: { enabled: false },
                  fontSize: 12,
                  lineNumbers: "on",
                  scrollBeyondLastLine: false,
                  wordWrap: "off",
                  automaticLayout: true,
                }}
              />
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

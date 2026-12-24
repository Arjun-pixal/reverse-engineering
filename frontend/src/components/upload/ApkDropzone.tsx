import { useRef, useState } from "react";
import { AlertCircle, CheckCircle2, FileArchive, UploadCloud } from "lucide-react";
import { uploadApkFile } from "@/api/projects";
import { extractErrorMessage } from "@/api/client";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { cn, formatBytes } from "@/lib/utils";
import type { ApkArtifact } from "@/types/api";

interface ApkDropzoneProps {
  projectId: string;
  onUploaded: (artifact: ApkArtifact) => void;
}

export function ApkDropzone({ projectId, onUploaded }: ApkDropzoneProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [selectedName, setSelectedName] = useState<string | null>(null);
  const [selectedSize, setSelectedSize] = useState<number>(0);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  async function handleFile(file: File) {
    setError(null);
    setSuccess(null);

    if (!file.name.toLowerCase().endsWith(".apk")) {
      setError("Only Android .apk files are accepted.");
      return;
    }

    setSelectedName(file.name);
    setSelectedSize(file.size);
    setUploading(true);
    setProgress(0);

    try {
      const artifact = await uploadApkFile(projectId, file, (pct) => setProgress(pct));
      setProgress(100);
      setSuccess(
        artifact.is_duplicate
          ? `Uploaded "${artifact.original_filename}". Notice: identical SHA-256 already exists in your projects (duplicate detected).`
          : `Successfully validated and extracted metadata for "${artifact.original_filename}".`
      );
      onUploaded(artifact);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setUploading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  return (
    <div className="space-y-3">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          if (!uploading) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          if (uploading) return;
          const file = e.dataTransfer.files?.[0];
          if (file) void handleFile(file);
        }}
        className={cn(
          "flex flex-col items-center justify-center rounded-lg border-2 border-dashed p-8 text-center transition-colors",
          dragging
            ? "border-primary bg-primary/10"
            : "border-border bg-muted/30 hover:border-primary/50"
        )}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".apk,application/vnd.android.package-archive"
          className="hidden"
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) void handleFile(file);
          }}
        />
        <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-primary/15 text-primary">
          <UploadCloud className="h-6 w-6" />
        </div>
        <p className="text-sm font-medium">
          Drag & drop an authorized Android APK here
        </p>
        <p className="mt-1 text-xs text-muted-foreground">
          Validated for archive safety, SHA-256 hash, path traversal, and expansion ratio. Never executed.
        </p>
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="mt-4"
          disabled={uploading}
          onClick={() => inputRef.current?.click()}
        >
          <FileArchive className="h-4 w-4" />
          {uploading ? "Uploading & Inspecting..." : "Choose APK File"}
        </Button>

        {uploading && (
          <div className="mt-5 w-full max-w-md space-y-1.5 text-left">
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span className="truncate">
                {selectedName} ({formatBytes(selectedSize)})
              </span>
              <span className="font-mono">{progress}%</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-secondary">
              <div
                className="h-full bg-primary transition-all duration-150"
                style={{ width: `${progress}%` }}
              />
            </div>
          </div>
        )}
      </div>

      {error && (
        <Alert variant="destructive" className="flex items-start gap-2">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </Alert>
      )}
      {success && (
        <Alert variant="success" className="flex items-start gap-2">
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" />
          <span>{success}</span>
        </Alert>
      )}
    </div>
  );
}

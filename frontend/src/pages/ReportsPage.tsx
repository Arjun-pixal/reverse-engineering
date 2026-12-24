import { useState } from "react";
import { useParams } from "react-router-dom";
import { Download, FileBarChart2, FileJson, FileText } from "lucide-react";
import { downloadReport } from "@/api/analysis";
import { extractErrorMessage } from "@/api/client";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export function ReportsPage() {
  const { projectId = "" } = useParams();
  const [downloading, setDownloading] = useState<"json" | "pdf" | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleDownload(format: "json" | "pdf") {
    setError(null);
    setDownloading(format);
    try {
      await downloadReport(projectId, format);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setDownloading(null);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Reports</h1>
        <p className="text-sm text-muted-foreground">
          Export structured, secret-redacted static APK analysis reports in JSON or PDF format.
        </p>
      </div>

      {error && <Alert variant="destructive">{error}</Alert>}

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <FileText className="h-5 w-5 text-primary" />
              PDF Assessment Report
            </CardTitle>
            <CardDescription>
              Formatted multi-page PDF containing metadata, frameworks, architecture counts, permissions, redacted security findings, static performance indicators, and analysis limitations.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Button
              onClick={() => void handleDownload("pdf")}
              disabled={downloading !== null}
            >
              <Download className="h-4 w-4" />
              {downloading === "pdf" ? "Generating PDF..." : "Download PDF Report"}
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <FileJson className="h-5 w-5 text-primary" />
              JSON Machine-Readable Report
            </CardTitle>
            <CardDescription>
              Complete structured JSON export suitable for archival, automated checks, or external review. All sensitive pattern matches are redacted.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Button
              variant="outline"
              onClick={() => void handleDownload("json")}
              disabled={downloading !== null}
            >
              <Download className="h-4 w-4" />
              {downloading === "json" ? "Generating JSON..." : "Download JSON Report"}
            </Button>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <FileBarChart2 className="h-4 w-4 text-primary" />
            Included Report Sections
          </CardTitle>
        </CardHeader>
        <CardContent>
          <ul className="list-disc space-y-1 pl-5 text-xs text-muted-foreground">
            <li>Project summary, APK SHA-256, size, compression ratio, and duplicate status</li>
            <li>Application metadata, SDK levels, DEX count, native ABIs, and signing container info</li>
            <li>Multi-signal framework detection with confidence scores and evidence</li>
            <li>Manifest component counts (activities, services, receivers, providers)</li>
            <li>Classified permissions & detected third-party SDK inventory</li>
            <li>Defensive security observations with mandatory secret redaction and remediation guidance</li>
            <li>Static performance indicators (with explicit runtime-measurement disclaimer)</li>
            <li>Honest extraction and static analysis limitations</li>
          </ul>
        </CardContent>
      </Card>
    </div>
  );
}

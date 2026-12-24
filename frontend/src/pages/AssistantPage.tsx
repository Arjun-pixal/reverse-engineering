import { FormEvent, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Bot, Send, ShieldCheck } from "lucide-react";
import { listAiProviders, sendAssistantMessage, type AiChatResponse } from "@/api/analysis";
import { extractErrorMessage } from "@/api/client";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

interface MessageItem {
  role: "user" | "assistant";
  text: string;
  provider?: string;
  citations?: AiChatResponse["citations"];
  limitations?: string[];
}

const QUICK_PROMPTS = [
  "What technologies and frameworks were detected?",
  "Summarize the declared permissions and potential security risks.",
  "What API or URL references were discovered?",
  "What static performance indicators should I review?",
];

export function AssistantPage() {
  const { projectId = "" } = useParams();
  const [provider, setProvider] = useState("local_evidence");
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<MessageItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  const providersQuery = useQuery({
    queryKey: ["ai-providers", projectId],
    queryFn: () => listAiProviders(projectId),
    enabled: Boolean(projectId),
  });

  const chatMutation = useMutation({
    mutationFn: (q: string) => sendAssistantMessage(projectId, provider, q),
    onSuccess: (resp) => {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: resp.answer,
          provider: resp.provider,
          citations: resp.citations,
          limitations: resp.limitations,
        },
      ]);
    },
    onError: (err) => setError(extractErrorMessage(err)),
  });

  function submitQuestion(q: string) {
    const trimmed = q.trim();
    if (trimmed.length < 2) return;
    setError(null);
    setMessages((prev) => [...prev, { role: "user", text: trimmed }]);
    setQuestion("");
    chatMutation.mutate(trimmed);
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    submitQuestion(question);
  }

  const selectedProvider = providersQuery.data?.providers.find((p) => p.id === provider);
  const needsConsent =
    Boolean(selectedProvider?.external) && !providersQuery.data?.external_ai_consent;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">AI Assistant</h1>
          <p className="text-sm text-muted-foreground">
            Evidence-grounded retrieval assistant. Uploaded APK text is isolated as untrusted data and secrets are redacted.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <label className="text-xs text-muted-foreground" htmlFor="ai-provider">
            Provider:
          </label>
          <select
            id="ai-provider"
            value={provider}
            onChange={(e) => setProvider(e.target.value)}
            className="h-9 rounded-md border border-input bg-card px-2.5 text-xs"
          >
            {(providersQuery.data?.providers ?? [
              { id: "local_evidence", name: "Local Evidence Engine", configured: true, external: false, description: "" },
            ]).map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} {p.external ? "(External)" : "(Local)"} {p.configured ? "" : "— Not configured"}
              </option>
            ))}
          </select>
        </div>
      </div>

      {needsConsent && (
        <Alert variant="warning" className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <span className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-amber-500" />
            External AI consent is currently disabled for this project.
          </span>
          <Link to={`/projects/${projectId}/settings`} className="font-medium text-primary hover:underline">
            Enable in Settings →
          </Link>
        </Alert>
      )}

      <Card className="flex h-[540px] flex-col">
        <CardHeader className="border-b border-border py-3">
          <CardTitle className="flex items-center gap-2 text-sm">
            <Bot className="h-4 w-4 text-primary" />
            Project-Scoped Evidence Chat
          </CardTitle>
          <CardDescription className="text-xs">
            Responses cite analyzed files and findings and report clear limitations when evidence is insufficient.
          </CardDescription>
        </CardHeader>

        <CardContent className="flex-1 space-y-4 overflow-y-auto p-4">
          {messages.length === 0 && (
            <div className="space-y-3 py-6 text-center">
              <p className="text-sm text-muted-foreground">Ask a question grounded in your analyzed APK:</p>
              <div className="flex flex-wrap justify-center gap-2">
                {QUICK_PROMPTS.map((qp) => (
                  <Button
                    key={qp}
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => submitQuestion(qp)}
                  >
                    {qp}
                  </Button>
                ))}
              </div>
            </div>
          )}

          {messages.map((msg, idx) => (
            <div
              key={idx}
              className={`rounded-lg border p-3.5 text-sm ${
                msg.role === "user"
                  ? "ml-auto max-w-xl border-primary/30 bg-primary/10"
                  : "mr-auto max-w-3xl border-border bg-muted/30"
              }`}
            >
              <div className="mb-1 flex items-center gap-2 text-[11px] font-medium text-muted-foreground">
                <span>{msg.role === "user" ? "You" : "Reverse AI Studio"}</span>
                {msg.provider && <Badge variant="outline">{msg.provider}</Badge>}
              </div>
              <p className="whitespace-pre-wrap text-xs leading-relaxed">{msg.text}</p>
              {msg.citations && msg.citations.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-1.5 border-t border-border pt-2">
                  {msg.citations.slice(0, 6).map((c, ci) => (
                    <Badge key={ci} variant="secondary" className="text-[10px]">
                      Ref: {c.source}
                    </Badge>
                  ))}
                </div>
              )}
              {msg.limitations && msg.limitations.length > 0 && (
                <p className="mt-2 text-[10px] italic text-muted-foreground">
                  Limitations: {msg.limitations[0]}
                </p>
              )}
            </div>
          ))}

          {error && <Alert variant="destructive" className="text-xs">{error}</Alert>}
        </CardContent>

        <form onSubmit={handleSubmit} className="flex items-center gap-2 border-t border-border p-3">
          <Input
            placeholder="Ask about frameworks, architecture, permissions, APIs, or security findings..."
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            disabled={chatMutation.isPending}
          />
          <Button type="submit" disabled={chatMutation.isPending || needsConsent}>
            <Send className="h-4 w-4" />
            {chatMutation.isPending ? "Thinking..." : "Ask"}
          </Button>
        </form>
      </Card>
    </div>
  );
}

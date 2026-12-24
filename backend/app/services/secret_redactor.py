from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# Patterns for defensive secret redaction before storing findings, reports, or AI requests.
_SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("AWS Access Key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("Google API Key", re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b")),
    ("JWT Token", re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\b")),
    ("Bearer Token", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9\-._~+/]+=*")),
    (
        "Private Key Block",
        re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]{0,4000}?-----END [A-Z ]*PRIVATE KEY-----"),
    ),
    ("OpenAI-style Key", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    (
        "Generic Credential Assignment",
        re.compile(
            r"(?i)\b(password|passwd|secret|api_?key|access_?token|client_?secret|auth_?token|token)\s*[:=]\s*['\"]?([A-Za-z0-9\-._~+/=]{6,})['\"]?"
        ),
    ),
]

_SENSITIVE_QUERY_KEYS = {
    "key",
    "api_key",
    "apikey",
    "token",
    "access_token",
    "auth",
    "authorization",
    "secret",
    "client_secret",
    "password",
    "passwd",
    "sig",
    "signature",
    "jwt",
    "session",
}


def redact_secrets(text: str) -> str:
    """Mask potential credentials, tokens, and keys inside any text before output or AI calls."""
    if not text:
        return text
    redacted = text
    for label, pattern in _SECRET_PATTERNS:
        if label == "Generic Credential Assignment":
            redacted = pattern.sub(lambda m: f"{m.group(1)}=[REDACTED]", redacted)
        else:
            redacted = pattern.sub(f"[REDACTED_{label.upper().replace(' ', '_')}]", redacted)
    return redacted


def mask_url_sensitive_params(url: str) -> tuple[str, bool]:
    """Mask sensitive query parameter values in a discovered URL reference."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return redact_secrets(url), False

    if not parts.query:
        return url, False

    changed = False
    new_pairs: list[tuple[str, str]] = []
    for k, v in parse_qsl(parts.query, keep_blank_values=True):
        if k.lower() in _SENSITIVE_QUERY_KEYS and v:
            new_pairs.append((k, "[REDACTED]"))
            changed = True
        else:
            new_pairs.append((k, v))

    if not changed:
        return url, False
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(new_pairs, safe="[]"), parts.fragment)), True


def find_secret_indicators(text: str) -> list[dict[str, str]]:
    """Detect potential secret patterns and return ONLY redacted previews."""
    hits: list[dict[str, str]] = []
    for label, pattern in _SECRET_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue
        raw = match.group(0)
        preview = f"{raw[:4]}…[REDACTED]" if len(raw) > 8 else "[REDACTED]"
        hits.append({"type": label, "redacted_preview": preview})
    return hits

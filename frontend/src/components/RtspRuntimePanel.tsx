import { useEffect, useMemo, useState } from "react";

import {
  getRtspRuntimePreview,
  importRtspRuntimeSources,
  type RtspRuntimeImportResponse,
  type RtspRuntimePreviewResponse,
} from "../api/videoSources";

interface RtspRuntimePanelProps {
  onImported: () => Promise<void>;
}

function formatIssues(issues: string[]): string {
  return issues.length > 0 ? issues.join(" ") : "Ready for analyst-controlled import.";
}

export function RtspRuntimePanel({ onImported }: RtspRuntimePanelProps) {
  const [preview, setPreview] = useState<RtspRuntimePreviewResponse | null>(null);
  const [importResult, setImportResult] = useState<RtspRuntimeImportResponse | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isImporting, setIsImporting] = useState(false);

  const canImport = useMemo(
    () =>
      Boolean(
        preview?.configured &&
          preview.source_count > 0 &&
          preview.valid_count === preview.source_count &&
          preview.issues.length === 0,
      ),
    [preview],
  );

  async function refreshPreview() {
    setIsLoading(true);
    setMessage(null);
    try {
      setPreview(await getRtspRuntimePreview());
    } catch (unknownError) {
      setMessage(unknownError instanceof Error ? unknownError.message : "Unable to load RTSP runtime preview.");
    } finally {
      setIsLoading(false);
    }
  }

  async function handleImport() {
    setIsImporting(true);
    setMessage(null);
    try {
      const result = await importRtspRuntimeSources();
      setImportResult(result);
      setMessage(result.message);
      await onImported();
      await refreshPreview();
    } catch (unknownError) {
      setMessage(unknownError instanceof Error ? unknownError.message : "Unable to import RTSP runtime sources.");
    } finally {
      setIsImporting(false);
    }
  }

  useEffect(() => {
    void refreshPreview();
  }, []);

  return (
    <div className="rtsp-runtime-panel">
      <div className="rtsp-runtime-panel__header">
        <div>
          <p className="eyebrow">Private runtime configuration</p>
          <h2>RTSP runtime preview and import</h2>
          <p>
            Preview env-only RTSP sources with redacted URIs, then manually import them into the
            local source registry without starting streams automatically.
          </p>
        </div>
        <div className="rtsp-runtime-panel__actions">
          <button type="button" onClick={() => void refreshPreview()} disabled={isLoading || isImporting}>
            {isLoading ? "Refreshing..." : "Refresh preview"}
          </button>
          <button type="button" onClick={() => void handleImport()} disabled={!canImport || isImporting}>
            {isImporting ? "Importing..." : "Import runtime sources"}
          </button>
        </div>
      </div>

      {message ? <p className="review-message">{message}</p> : null}

      <p className="review-message">
        {preview?.safety_boundary ??
          "RTSP runtime configuration is private environment data for evidence collection only; preview responses redact credentials."}
      </p>

      <dl className="rtsp-runtime-panel__stats">
        <div>
          <dt>Configured</dt>
          <dd>{preview ? (preview.configured ? "Yes" : "No") : "--"}</dd>
        </div>
        <div>
          <dt>Sources</dt>
          <dd>{preview ? preview.source_count : "--"}</dd>
        </div>
        <div>
          <dt>Valid</dt>
          <dd>{preview ? preview.valid_count : "--"}</dd>
        </div>
      </dl>

      {preview?.issues.length ? (
        <ul className="rtsp-runtime-panel__issues" aria-label="RTSP preview issues">
          {preview.issues.map((issue) => (
            <li key={issue}>{issue}</li>
          ))}
        </ul>
      ) : null}

      {preview && preview.items.length === 0 ? (
        <p className="empty-state">No RTSP runtime sources are configured in this environment.</p>
      ) : null}

      <div className="rtsp-runtime-panel__source-list">
        {preview?.items.map((item) => (
          <article className="rtsp-runtime-panel__source-card" key={`${item.index}-${item.name}`}>
            <header>
              <div>
                <strong>{item.name || `Source ${item.index + 1}`}</strong>
                <span>{item.uri_redacted}</span>
              </div>
              <span className={`status-pill status-pill--${item.valid ? "valid" : "invalid"}`}>
                {item.valid ? "valid" : "invalid"}
              </span>
            </header>
            <p>{formatIssues(item.issues)}</p>
          </article>
        ))}
      </div>

      {importResult ? (
        <section className="rtsp-runtime-panel__result" aria-label="RTSP import result">
          <h3>Last import result</h3>
          <p>
            Imported {importResult.imported_count} sources: {importResult.created_count} created,{" "}
            {importResult.updated_count} updated.
          </p>
          <p className="muted">{importResult.safety_boundary}</p>
          <ul>
            {importResult.items.map((item) => (
              <li key={item.source_id}>
                <strong>{item.name}</strong>
                <span>{item.action} · {item.uri_redacted}</span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}

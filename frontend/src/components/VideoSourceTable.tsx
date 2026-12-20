import { Play, Radar, Square } from "lucide-react";

import { type DetectorName, type VideoSource } from "../api/videoSources";

interface VideoSourceTableProps {
  sources: VideoSource[];
  detectorName: DetectorName;
  onDetectorChange: (detectorName: DetectorName) => void;
  onStart: (sourceId: string) => Promise<void>;
  onStop: (sourceId: string) => Promise<void>;
  onDetect: (sourceId: string, detectorName: DetectorName) => Promise<void>;
}

function formatHealthDetail(source: VideoSource): string {
  if (source.seconds_since_latest_frame === null) {
    return "No frame received";
  }
  return `${Math.round(source.seconds_since_latest_frame)}s since latest frame`;
}

function formatSourceLocation(source: VideoSource): string {
  if (source.source_type === "rtsp" || source.source_type === "webrtc") {
    return "Private stream URI hidden; use runtime preview for redacted validation.";
  }
  return source.uri;
}

export function VideoSourceTable({
  sources,
  detectorName,
  onDetectorChange,
  onStart,
  onStop,
  onDetect,
}: VideoSourceTableProps) {
  if (sources.length === 0) {
    return <p className="empty-state">No video sources registered yet.</p>;
  }

  return (
    <div className="table-wrap">
      <table>
        <caption>
          <label className="detector-select">
            Detector
            <select
              value={detectorName}
              onChange={(event) => onDetectorChange(event.target.value as DetectorName)}
            >
              <option value="baseline_cv">Baseline CV</option>
              <option value="yolo">YOLO (optional model)</option>
            </select>
          </label>
        </caption>
        <thead>
          <tr>
            <th>Name</th>
            <th>Status</th>
            <th>FPS</th>
            <th>Frames</th>
            <th>Extracted</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {sources.map((source) => (
            <tr key={source.id}>
              <td>
                <strong>{source.name}</strong>
                <span>{formatSourceLocation(source)}</span>
                {source.health_diagnostic.action_required ? (
                  <em>{source.health_diagnostic.operator_next_step}</em>
                ) : null}
              </td>
              <td>
                <span className={`status-pill status-pill--${source.status}`}>{source.status}</span>
                <span className={`status-pill status-pill--${source.health_status}`}>
                  {source.health_status}
                </span>
                <span>{source.health_diagnostic.summary}</span>
                <span>{formatHealthDetail(source)}</span>
              </td>
              <td>{source.fps?.toFixed(2) ?? "-"}</td>
              <td>{source.frame_count}</td>
              <td>{source.extracted_frame_count}</td>
              <td>
                <div className="action-row">
                  <button type="button" onClick={() => onStart(source.id)}>
                    <Play aria-hidden="true" /> Start
                  </button>
                  <button type="button" onClick={() => onStop(source.id)}>
                    <Square aria-hidden="true" /> Stop
                  </button>
                  <button
                    type="button"
                    onClick={() => onDetect(source.id, detectorName)}
                    disabled={source.extracted_frame_count === 0}
                  >
                    <Radar aria-hidden="true" /> Detect
                  </button>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}


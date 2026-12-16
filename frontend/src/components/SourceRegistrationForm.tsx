import { FormEvent, useState } from "react";

import { type SourceType, type VideoSourceCreate } from "../api/videoSources";

interface SourceRegistrationFormProps {
  onSubmit: (payload: VideoSourceCreate) => Promise<void>;
}

export function SourceRegistrationForm({ onSubmit }: SourceRegistrationFormProps) {
  const [name, setName] = useState("UCF Aerial Sample");
  const [sourceType, setSourceType] = useState<SourceType>("file");
  const [uri, setUri] = useState("sample_videos/ucf_aerial/actions1.mpg");
  const [frameSampleRate, setFrameSampleRate] = useState(1);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSubmitting(true);
    try {
      await onSubmit({
        name,
        source_type: sourceType,
        uri,
        frame_sample_rate: frameSampleRate,
      });
      setName("");
      setUri("");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <form className="source-form" onSubmit={handleSubmit}>
      <label>
        Source name
        <input value={name} onChange={(event) => setName(event.target.value)} required />
      </label>
      <label>
        Source type
        <select
          value={sourceType}
          onChange={(event) => setSourceType(event.target.value as SourceType)}
        >
          <option value="file">Local file</option>
          <option value="rtsp">RTSP drone feed</option>
          <option value="webrtc">WebRTC feed</option>
          <option value="synthetic">Synthetic source</option>
        </select>
      </label>
      <label>
        Video URI or data-relative path
        <input value={uri} onChange={(event) => setUri(event.target.value)} required />
      </label>
      <label>
        Frame sample rate
        <input
          min="0.1"
          max="30"
          step="0.1"
          type="number"
          value={frameSampleRate}
          onChange={(event) => setFrameSampleRate(Number(event.target.value))}
          required
        />
      </label>
      <button type="submit" disabled={isSubmitting}>
        {isSubmitting ? "Registering..." : "Register source"}
      </button>
    </form>
  );
}


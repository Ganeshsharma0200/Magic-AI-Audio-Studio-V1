import React, { useRef, useState } from "react";
import { Mic, Square } from "lucide-react";
import { uploadStudioFile } from "../services/api";

interface Props {
  onRecorded: (filePath: string, previewUrl: string) => void;
}

export const MicRecorder: React.FC<Props> = ({ onRecorded }) => {
  const [recording, setRecording] = useState(false);
  const [status, setStatus] = useState("");
  const mediaRecRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);

  const start = async () => {
    setStatus("");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const rec = new MediaRecorder(stream);
      chunksRef.current = [];
      rec.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };
      rec.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunksRef.current, { type: rec.mimeType || "audio/webm" });
        setStatus("Uploading microphone recording...");
        try {
          const uploaded = await uploadStudioFile(blob, "voice_mic", `mic_${Date.now()}.webm`);
          const url = URL.createObjectURL(blob);
          setStatus("Microphone sample ready.");
          onRecorded(uploaded.file_path, url);
        } catch (err: any) {
          setStatus(`Upload error: ${err.message}`);
        }
      };
      rec.start();
      mediaRecRef.current = rec;
      setRecording(true);
    } catch (err: any) {
      setStatus(`Microphone unavailable: ${err.message}`);
    }
  };

  const stop = () => {
    mediaRecRef.current?.stop();
    setRecording(false);
  };

  return (
    <div className="flex items-center gap-3">
      {!recording ? (
        <button
          type="button"
          onClick={start}
          className="px-3 py-2 rounded-lg bg-rose-600 hover:bg-rose-500 text-white text-sm font-medium flex items-center gap-2"
        >
          <Mic className="w-4 h-4" />
          Record Microphone
        </button>
      ) : (
        <button
          type="button"
          onClick={stop}
          className="px-3 py-2 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 text-sm font-semibold flex items-center gap-2 animate-pulse"
        >
          <Square className="w-4 h-4" />
          Stop Recording
        </button>
      )}
      {status && <span className="text-xs text-slate-400">{status}</span>}
    </div>
  );
};

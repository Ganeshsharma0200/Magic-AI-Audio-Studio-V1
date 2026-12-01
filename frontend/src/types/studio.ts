export type NavModuleId =
  | "dashboard"
  | "song_gen"
  | "lyrics_gen"
  | "voice_clone"
  | "voice_library"
  | "voiceover"
  | "cover_songs"
  | "instrumental_gen"
  | "dubbing"
  | "separator"
  | "editor"
  | "mastering"
  | "training"
  | "datasets"
  | "bulk_queue"
  | "lyrics_video"
  | "projects"
  | "models"
  | "downloads"
  | "settings"
  | "monitor"
  | "logs";

export type UILanguage = "en" | "hi";

export interface TelemetryData {
  timestamp: number;
  cpu_percent: number;
  ram_total_gb: number;
  ram_free_gb: number;
  ram_percent: number;
  disk_free_gb: number;
  disk_total_gb: number;
  gpu?: {
    name: string;
    vram_total_gb: number;
    vram_free_gb: number;
    vram_used_mb: number;
    vram_total_mb: number;
    temperature_c?: number | null;
    utilization_pct?: number | null;
    driver_version?: string;
  } | null;
  has_nvidia_gpu: boolean;
  active_gpu_engine?: string | null;
  active_gpu_job_id?: string | null;
  hardware_tier: string;
}

export interface VoiceProfile {
  id: string;
  name: string;
  voice_type: "speech" | "singing" | "both";
  language: string;
  description: string;
  authorization_confirmed: number;
  authorization_note: string;
  original_path: string;
  processed_path: string;
  embedding_path: string;
  rvc_checkpoint_path: string;
  rvc_index_path: string;
  default_pitch: number;
  quality_report?: Record<string, any>;
  compatibility?: Record<string, any>;
  created_at: number;
}

export interface SongRecord {
  id: string;
  project_id: string;
  title: string;
  mode: string;
  prompt: string;
  lyrics: string;
  genre: string;
  mood: string;
  language: string;
  voice_profile_id?: string | null;
  duration_sec: number;
  bpm?: number | null;
  key_scale: string;
  output_path: string;
  stems?: Record<string, string>;
  created_at: number;
}

export interface StudioJob {
  id: string;
  project_id: string;
  job_type: string;
  mode: string;
  title: string;
  status: "queued" | "running" | "paused" | "completed" | "failed" | "cancelled" | "skipped";
  progress_pct: number;
  stage: string;
  retries: number;
  priority: number;
  error?: string | null;
  output_path?: string;
  result?: Record<string, any>;
  resource_class: string;
  created_at: number;
  started_at?: number | null;
  finished_at?: number | null;
}

export interface PlayableTrack {
  title: string;
  subtitle?: string;
  filePath: string;
  peaks?: number[];
}

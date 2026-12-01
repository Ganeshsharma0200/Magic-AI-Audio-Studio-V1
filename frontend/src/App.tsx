import React, { useEffect, useState } from "react";
import {
  Activity, Cpu, Database, Disc3, Download, FileAudio, FileText, Film, FolderOpen, Globe,
  HardDrive, LayoutDashboard, Layers, ListChecks, Menu, Mic2, Moon, Music, PackageCheck,
  Scissors, Settings as SettingsIcon, Sliders, Sun, Terminal, UserCheck, Users,
} from "lucide-react";
import { MODULE_LABELS, UI_STRINGS } from "./i18n/translations";
import { NavModuleId, PlayableTrack, SongRecord, StudioJob, TelemetryData, UILanguage, VoiceProfile } from "./types/studio";
import { apiRequest } from "./services/api";
import { WaveformPlayer } from "./components/WaveformPlayer";
import { CoverSongsView, LyricsGeneratorView, SongGeneratorView, VoiceoverView } from "./views/GenerationViews";
import {
  AudioEditorView, AudioMasteringView, DubbingView, LyricsVideoView,
  SeparatorView, VoiceCloningView, VoiceLibraryView,
} from "./views/VoiceAndMediaViews";
import {
  BulkQueueView, DashboardView, DatasetManagerView, DownloadManagerView,
  LogsDiagnosticsView, ModelManagerView, ProjectLibraryView, SettingsView,
  SystemMonitorView, TrainingStudioView,
} from "./views/StudioOpsViews";

const NAV_ITEMS: { id: NavModuleId; icon: React.FC<{ className?: string }> }[] = [
  { id: "dashboard", icon: LayoutDashboard },
  { id: "song_gen", icon: Music },
  { id: "lyrics_gen", icon: FileText },
  { id: "voice_clone", icon: UserCheck },
  { id: "voice_library", icon: Users },
  { id: "voiceover", icon: Mic2 },
  { id: "cover_songs", icon: Disc3 },
  { id: "instrumental_gen", icon: FileAudio },
  { id: "dubbing", icon: Globe },
  { id: "separator", icon: Layers },
  { id: "editor", icon: Scissors },
  { id: "mastering", icon: Sliders },
  { id: "training", icon: Cpu },
  { id: "datasets", icon: Database },
  { id: "bulk_queue", icon: ListChecks },
  { id: "lyrics_video", icon: Film },
  { id: "projects", icon: FolderOpen },
  { id: "models", icon: PackageCheck },
  { id: "downloads", icon: Download },
  { id: "settings", icon: SettingsIcon },
  { id: "monitor", icon: Activity },
  { id: "logs", icon: Terminal },
];

export default function App() {
  const [activeNav, setActiveNav] = useState<NavModuleId>("dashboard");
  const [collapsed, setCollapsed] = useState(false);
  const [uiLang, setUiLang] = useState<UILanguage>("en");
  const [dark, setDark] = useState(true);

  const [telemetry, setTelemetry] = useState<TelemetryData | null>(null);
  const [voices, setVoices] = useState<VoiceProfile[]>([]);
  const [songs, setSongs] = useState<SongRecord[]>([]);
  const [jobs, setJobs] = useState<StudioJob[]>([]);
  const [currentTrack, setCurrentTrack] = useState<PlayableTrack | null>(null);

  const refreshAll = async () => {
    try {
      const [hw, v, s, j] = await Promise.all([
        apiRequest("/api/system/hardware"),
        apiRequest("/api/voices"),
        apiRequest("/api/songs"),
        apiRequest("/api/jobs"),
      ]);
      setTelemetry(hw.live);
      setVoices(v.voices || []);
      setSongs(s.songs || []);
      setJobs(j.jobs || []);
    } catch {
      // Backend still starting
    }
  };

  useEffect(() => {
    refreshAll();
    const timer = setInterval(refreshAll, 5000);
    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${window.location.host}/ws/events`);
    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        if (msg.type === "telemetry" && msg.telemetry) setTelemetry(msg.telemetry);
        if (msg.type === "job_update") refreshAll();
      } catch {}
    };
    return () => {
      clearInterval(timer);
      ws.close();
    };
  }, []);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    document.documentElement.classList.toggle("light", !dark);
  }, [dark]);

  const labels = MODULE_LABELS[uiLang];
  const t = UI_STRINGS[uiLang];

  const renderMain = () => {
    switch (activeNav) {
      case "dashboard":
        return <DashboardView telemetry={telemetry} songs={songs} voices={voices} jobs={jobs} onNavigate={setActiveNav} onPlayTrack={setCurrentTrack} />;
      case "song_gen":
        return <SongGeneratorView voices={voices} songs={songs} jobs={jobs} onPlayTrack={setCurrentTrack} onRefresh={refreshAll} />;
      case "instrumental_gen":
        return <SongGeneratorView voices={voices} songs={songs} jobs={jobs} onPlayTrack={setCurrentTrack} onRefresh={refreshAll} defaultInstrumental />;
      case "lyrics_gen":
        return <LyricsGeneratorView />;
      case "voice_clone":
        return <VoiceCloningView onPlayTrack={setCurrentTrack} onRefresh={refreshAll} />;
      case "voice_library":
        return <VoiceLibraryView voices={voices} onPlayTrack={setCurrentTrack} onRefresh={refreshAll} />;
      case "voiceover":
        return <VoiceoverView voices={voices} onPlayTrack={setCurrentTrack} onRefresh={refreshAll} />;
      case "cover_songs":
        return <CoverSongsView voices={voices} onPlayTrack={setCurrentTrack} onRefresh={refreshAll} />;
      case "dubbing":
        return <DubbingView voices={voices} onPlayTrack={setCurrentTrack} />;
      case "separator":
        return <SeparatorView onPlayTrack={setCurrentTrack} />;
      case "editor":
        return <AudioEditorView onPlayTrack={setCurrentTrack} />;
      case "mastering":
        return <AudioMasteringView onPlayTrack={setCurrentTrack} />;
      case "lyrics_video":
        return <LyricsVideoView />;
      case "training":
        return <TrainingStudioView voices={voices} />;
      case "datasets":
        return <DatasetManagerView />;
      case "bulk_queue":
        return <BulkQueueView jobs={jobs} voices={voices} onRefresh={refreshAll} onPlayTrack={setCurrentTrack} />;
      case "projects":
        return <ProjectLibraryView onPlayTrack={setCurrentTrack} />;
      case "models":
        return <ModelManagerView />;
      case "downloads":
        return <DownloadManagerView />;
      case "settings":
        return <SettingsView uiLang={uiLang} setUiLang={setUiLang} dark={dark} setDark={setDark} />;
      case "monitor":
        return <SystemMonitorView telemetry={telemetry} />;
      case "logs":
        return <LogsDiagnosticsView />;
    }
  };

  return (
    <div className={`h-screen flex flex-col ${dark ? "bg-slate-950 text-slate-100" : "bg-slate-100 text-slate-900"}`}>
      <header className="h-13 border-b border-slate-800/80 bg-slate-900/90 px-4 py-2 flex items-center justify-between gap-4 shrink-0">
        <div className="flex items-center gap-3">
          <button onClick={() => setCollapsed(!collapsed)} className="p-1.5 rounded-lg hover:bg-slate-800 text-slate-300" aria-label="Toggle sidebar">
            <Menu className="w-5 h-5" />
          </button>
          <span className="font-bold tracking-tight bg-gradient-to-r from-sky-400 to-purple-400 bg-clip-text text-transparent">
            {t.studioTitle}
          </span>
          <span className="hidden md:inline text-[11px] px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
            {t.localMode}
          </span>
        </div>

        <div className="flex items-center gap-3 text-xs">
          {telemetry?.gpu && (
            <div className="hidden sm:flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-950 border border-slate-800 text-slate-300">
              <HardDrive className="w-3.5 h-3.5 text-sky-400" />
              <span>{telemetry.gpu.vram_free_gb}/{telemetry.gpu.vram_total_gb} GB VRAM</span>
              <span className="text-slate-500">•</span>
              <span className="text-sky-400">{telemetry.active_gpu_engine || t.idle}</span>
            </div>
          )}
          <button onClick={() => setUiLang(uiLang === "en" ? "hi" : "en")} className="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200">
            {uiLang === "en" ? "EN / हिं" : "हिं / EN"}
          </button>
          <button onClick={() => setDark(!dark)} className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200" aria-label="Toggle theme">
            {dark ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
          </button>
        </div>
      </header>

      <div className="flex-1 flex min-h-0">
        <aside className={`${collapsed ? "w-16" : "w-60"} border-r border-slate-800/80 bg-slate-900/70 overflow-y-auto shrink-0 transition-all duration-150`}>
          <nav className="p-2 space-y-0.5">
            {NAV_ITEMS.map(({ id, icon: Icon }) => {
              const active = activeNav === id;
              return (
                <button
                  key={id}
                  onClick={() => setActiveNav(id)}
                  title={labels[id]}
                  className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-medium transition ${
                    active ? "bg-sky-500/20 text-sky-300 border border-sky-500/30" : "text-slate-400 hover:bg-slate-800/70 hover:text-slate-100"
                  }`}
                >
                  <Icon className="w-4 h-4 shrink-0" />
                  {!collapsed && <span className="truncate">{labels[id]}</span>}
                </button>
              );
            })}
          </nav>
        </aside>

        <main className="flex-1 overflow-y-auto p-6">
          {renderMain()}
        </main>
      </div>

      <WaveformPlayer track={currentTrack} />
    </div>
  );
}

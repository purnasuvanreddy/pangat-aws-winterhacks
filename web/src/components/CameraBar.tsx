import { Camera, Compass, Flame, Home, Play } from 'lucide-react';
import { usePangatStore } from '../store/usePangatStore';
import type { CameraPreset } from '../types/pangat';

const PRESETS: Array<{ id: CameraPreset; label: string; icon: typeof Camera }> = [
  { id: 'aerial', label: 'Aerial', icon: Compass },
  { id: 'pavilion', label: 'Pavilion', icon: Home },
  { id: 'heater2', label: 'Heater #2', icon: Flame },
  { id: 'orbit', label: 'Auto-Orbit', icon: Play },
];

export function CameraBar() {
  const cameraPreset = usePangatStore((s) => s.cameraPreset);
  const setCameraPreset = usePangatStore((s) => s.setCameraPreset);
  const viewMode = usePangatStore((s) => s.viewMode);

  if (viewMode !== '3d') return null;

  return (
    <div className="glass-panel rounded-2xl p-1 flex items-center gap-1">
      {PRESETS.map(({ id, label, icon: Icon }) => {
        const active = cameraPreset === id;
        return (
          <button
            key={id}
            type="button"
            onClick={() => setCameraPreset(id)}
            className={`px-2.5 py-1.5 rounded-xl text-[11px] font-medium flex items-center gap-1.5 transition-all cursor-pointer ${
              active
                ? 'bg-amber-500/25 text-amber-200 border border-amber-400/50'
                : 'text-slate-400 hover:text-slate-100 border border-transparent'
            }`}
          >
            <Icon className="w-3.5 h-3.5" />
            <span>{label}</span>
          </button>
        );
      })}
    </div>
  );
}

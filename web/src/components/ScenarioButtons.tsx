import {
  FileDown,
  Flame,
  Loader2,
  RotateCcw,
  ShieldAlert,
  Sparkles,
  UserPlus,
  Zap,
} from 'lucide-react';
import { usePangatStore } from '../store/usePangatStore';

export function ScenarioButtons() {
  const plan = usePangatStore((s) => s.plan);
  const isSolving = usePangatStore((s) => s.isSolving);
  const isExporting = usePangatStore((s) => s.isExporting);
  const triggerSolve = usePangatStore((s) => s.triggerSolve);
  const killHeater2 = usePangatStore((s) => s.killHeater2);
  const addLateRsvp = usePangatStore((s) => s.addLateRsvp);
  const addRivalConflict = usePangatStore((s) => s.addRivalConflict);
  const triggerSimulated409 = usePangatStore((s) => s.triggerSimulated409);
  const exportTableCard = usePangatStore((s) => s.exportTableCard);
  const resetScenario = usePangatStore((s) => s.resetScenario);

  const heater2On = plan.tables.some((t) => t.heater_id === 'H2' && t.heater_on);

  return (
    <div className="space-y-2">
      <div className="text-[10px] font-semibold uppercase tracking-widest text-slate-400 px-0.5">
        Live Scenario Triggers
      </div>

      {/* Primary Hero CTA */}
      <button
        type="button"
        disabled={isSolving}
        onClick={() => triggerSolve('delta')}
        className="w-full px-3 py-2.5 rounded-xl bg-gradient-to-r from-emerald-500 to-teal-500 hover:from-emerald-400 hover:to-teal-400 disabled:opacity-60 text-slate-950 font-bold text-xs flex items-center justify-center gap-2 shadow-lg shadow-emerald-950/50 transition-all cursor-pointer"
      >
        {isSolving ? (
          <>
            <Loader2 className="w-4 h-4 animate-spin" />
            Running 6 SFN Workers...
          </>
        ) : (
          <>
            <Sparkles className="w-4 h-4" />
            Run Delta Re-Solve (6× AWS)
          </>
        )}
      </button>

      {/* Chaos injection buttons */}
      <div className="grid grid-cols-1 gap-1.5">
        <button
          type="button"
          onClick={killHeater2}
          className={`w-full px-3 py-2 rounded-xl text-xs font-semibold border flex items-center justify-between transition-all cursor-pointer ${
            heater2On
              ? 'bg-sky-500/12 hover:bg-sky-500/22 border-sky-400/40 text-sky-200'
              : 'bg-amber-500/18 hover:bg-amber-500/28 border-amber-400/50 text-amber-200'
          }`}
        >
          <span className="flex items-center gap-2">
            <Flame className="w-3.5 h-3.5" />
            {heater2On ? 'Kill Heater #2 (→ 8°C)' : 'Reignite Heater #2'}
          </span>
          <span className="text-[10px] opacity-80">{heater2On ? 'Zone B' : 'OFF'}</span>
        </button>

        <button
          type="button"
          onClick={addLateRsvp}
          className="w-full px-3 py-2 rounded-xl text-xs font-semibold bg-violet-500/12 hover:bg-violet-500/22 border border-violet-400/40 text-violet-200 flex items-center justify-between transition-all cursor-pointer"
        >
          <span className="flex items-center gap-2">
            <UserPlus className="w-3.5 h-3.5" />
            +4 Late RSVP (Wheelchair)
          </span>
          <span className="text-[10px] opacity-80">VIP</span>
        </button>

        <button
          type="button"
          onClick={addRivalConflict}
          className="w-full px-3 py-2 rounded-xl text-xs font-semibold bg-red-500/12 hover:bg-red-500/22 border border-red-400/40 text-red-200 flex items-center justify-between transition-all cursor-pointer"
        >
          <span className="flex items-center gap-2">
            <Zap className="w-3.5 h-3.5" />
            Add Rival-Uncle Conflict
          </span>
          <span className="text-[10px] opacity-80">Sep</span>
        </button>
      </div>

      {/* Secondary Utility Row */}
      <div className="grid grid-cols-3 gap-1.5 pt-1">
        <button
          type="button"
          onClick={triggerSimulated409}
          title="Preview DynamoDB Optimistic Locking 409 Modal"
          className="px-2 py-1.5 rounded-lg text-[10px] font-semibold bg-slate-800/70 hover:bg-red-950/60 border border-slate-600/50 hover:border-red-400/50 text-slate-200 flex items-center justify-center gap-1 transition-colors cursor-pointer"
        >
          <ShieldAlert className="w-3 h-3 text-red-400" />
          409 Test
        </button>

        <button
          type="button"
          disabled={isExporting}
          onClick={() => exportTableCard('html')}
          title="Export Printable Seating Cards (S3 Presigned URL)"
          className="px-2 py-1.5 rounded-lg text-[10px] font-semibold bg-slate-800/70 hover:bg-amber-950/60 border border-slate-600/50 hover:border-amber-400/50 text-slate-200 flex items-center justify-center gap-1 transition-colors cursor-pointer"
        >
          <FileDown className="w-3 h-3 text-amber-300" />
          S3 Card
        </button>

        <button
          type="button"
          onClick={resetScenario}
          title="Reset Jaipur Reception"
          className="px-2 py-1.5 rounded-lg text-[10px] font-semibold bg-slate-800/70 hover:bg-slate-700/80 border border-slate-600/50 text-slate-200 flex items-center justify-center gap-1 transition-colors cursor-pointer"
        >
          <RotateCcw className="w-3 h-3 text-slate-300" />
          Reset
        </button>
      </div>
    </div>
  );
}

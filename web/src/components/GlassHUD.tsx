import { useEffect, useState } from 'react';
import { AnimatePresence, animate, motion } from 'framer-motion';
import {
  Box,
  CheckCircle2,
  Cloud,
  Cpu,
  Layers,
  Map as MapIcon,
  Snowflake,
  Users,
  X,
} from 'lucide-react';
import { usePangatStore } from '../store/usePangatStore';
import { ScenarioButtons } from './ScenarioButtons';
import { NaiveToggle } from './NaiveToggle';
import { CameraBar } from './CameraBar';

function RollingNumber({ value, suffix = '' }: { value: number; suffix?: string }) {
  const [display, setDisplay] = useState(value);
  useEffect(() => {
    const controls = animate(display, value, {
      duration: 0.6,
      ease: 'easeOut',
      onUpdate: (latest) => setDisplay(Math.round(latest)),
    });
    return () => controls.stop();
  }, [value]);
  return (
    <span>
      {display}
      {suffix}
    </span>
  );
}

export function GlassHUD() {
  const apiMode = usePangatStore((s) => s.apiMode);
  const preset = usePangatStore((s) => s.preset);
  const plan = usePangatStore((s) => s.plan);
  const lastRun = usePangatStore((s) => s.lastRun);
  const activeWorkers = usePangatStore((s) => s.activeWorkers);
  const isSolving = usePangatStore((s) => s.isSolving);
  const viewMode = usePangatStore((s) => s.viewMode);
  const setViewMode = usePangatStore((s) => s.setViewMode);
  const initPlan = usePangatStore((s) => s.initPlan);
  const hoveredGuest = usePangatStore((s) => s.hoveredGuest);
  const selectedTableId = usePangatStore((s) => s.selectedTableId);
  const setSelectedTableId = usePangatStore((s) => s.setSelectedTableId);
  const toast = usePangatStore((s) => s.toast);

  const selectedTable = selectedTableId
    ? plan.tables.find((t) => t.id === selectedTableId) || null
    : null;
  const selectedGuests = selectedTable
    ? plan.guests.filter((g) => plan.assignments[g.id] === selectedTable.id)
    : [];

  return (
    <div className="pointer-events-none fixed inset-0 z-20 flex flex-col justify-between p-3 sm:p-4">
      {/* Top Bar */}
      <div className="flex items-start justify-between gap-3">
        {/* Brand + Jaipur 8°C Hook Badge */}
        <motion.div
          initial={{ y: -16, opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          className="pointer-events-auto glass-panel rounded-2xl px-4 py-2.5 flex items-center gap-3.5"
        >
          <div>
            <div className="flex items-center gap-2">
              <span className="text-lg font-extrabold tracking-tight text-white">
                Pangat<span className="text-amber-400">.</span>
              </span>
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-sky-500/20 border border-sky-400/40 text-sky-200 text-[10px] font-semibold">
                <Snowflake className="w-3 h-3" /> Jaipur · {plan.temp_c}°C
              </span>
              <span
                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold border ${
                  apiMode === 'live'
                    ? 'bg-emerald-500/20 border-emerald-400/50 text-emerald-200'
                    : 'bg-amber-500/15 border-amber-400/40 text-amber-200'
                }`}
              >
                <Cloud className="w-3 h-3" />
                {apiMode === 'live' ? 'AWS Live' : 'Mock Contract'} · v{plan.version}
              </span>
            </div>
            <p className="text-[11px] text-slate-400 mt-0.5">
              {plan.title} · {plan.guests.length} guests · {plan.tables.length} tables
            </p>
          </div>
        </motion.div>

        {/* Right Top Pills: 180 / 400 Preset + 3D / 2D Plan Toggle */}
        <motion.div
          initial={{ y: -16, opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          className="pointer-events-auto flex items-center gap-2 flex-wrap justify-end"
        >
          <div className="glass-pill rounded-xl p-1 flex items-center gap-0.5">
            <button
              type="button"
              onClick={() => initPlan('demo')}
              className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold transition-colors cursor-pointer flex items-center gap-1 ${
                preset === 'demo'
                  ? 'bg-amber-500/25 text-amber-200 border border-amber-400/45'
                  : 'text-slate-400 hover:text-white border border-transparent'
              }`}
            >
              <Users className="w-3 h-3" />
              180
            </button>
            <button
              type="button"
              onClick={() => initPlan('demo400')}
              className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold transition-colors cursor-pointer flex items-center gap-1 ${
                preset === 'demo400'
                  ? 'bg-violet-500/25 text-violet-200 border border-violet-400/45'
                  : 'text-slate-400 hover:text-white border border-transparent'
              }`}
            >
              <Layers className="w-3 h-3" />
              400 Stress
            </button>
          </div>

          <div className="glass-pill rounded-xl p-1 flex items-center gap-0.5">
            <button
              type="button"
              onClick={() => setViewMode('3d')}
              className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold transition-colors cursor-pointer flex items-center gap-1 ${
                viewMode === '3d'
                  ? 'bg-emerald-500/25 text-emerald-200 border border-emerald-400/45'
                  : 'text-slate-400 hover:text-white border border-transparent'
              }`}
            >
              <Box className="w-3 h-3" />
              3D
            </button>
            <button
              type="button"
              onClick={() => setViewMode('2d')}
              className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold transition-colors cursor-pointer flex items-center gap-1 ${
                viewMode === '2d'
                  ? 'bg-sky-500/25 text-sky-200 border border-sky-400/45'
                  : 'text-slate-400 hover:text-white border border-transparent'
              }`}
            >
              <MapIcon className="w-3 h-3" />
              2D Plan
            </button>
          </div>
        </motion.div>
      </div>

      {/* Middle Left Side Rail (KPIs + Scenarios + 6-Worker SFN Bar) */}
      <div className="flex-1 flex items-center justify-between min-h-0 py-3">
        <motion.aside
          initial={{ x: -24, opacity: 0 }}
          animate={{ x: 0, opacity: 1 }}
          transition={{ type: 'spring', stiffness: 260, damping: 24 }}
          className="pointer-events-auto glass-panel rounded-2xl p-3.5 w-[268px] max-h-full overflow-y-auto hud-scroll flex flex-col gap-3.5"
        >
          {/* Rolling KPI Grid */}
          <div className="grid grid-cols-3 gap-1.5">
            <div className="rounded-xl bg-slate-950/55 border border-slate-700/50 p-2 text-center">
              <div
                className={`text-base font-extrabold leading-none ${
                  plan.metrics.hard_conflicts === 0 ? 'text-emerald-400' : 'text-red-400'
                }`}
              >
                <RollingNumber value={plan.metrics.hard_conflicts} />
              </div>
              <div className="text-[9px] uppercase tracking-wider text-slate-400 mt-1">
                Conflicts
              </div>
            </div>
            <div className="rounded-xl bg-slate-950/55 border border-slate-700/50 p-2 text-center">
              <div className="text-base font-extrabold leading-none text-amber-300">
                <RollingNumber value={plan.metrics.warmth_score} />
              </div>
              <div className="text-[9px] uppercase tracking-wider text-slate-400 mt-1">
                Warmth
              </div>
            </div>
            <div className="rounded-xl bg-slate-950/55 border border-slate-700/50 p-2 text-center">
              <div className="text-base font-extrabold leading-none text-sky-300">
                {(plan.metrics.solve_ms / 1000).toFixed(1)}s
              </div>
              <div className="text-[9px] uppercase tracking-wider text-slate-400 mt-1">
                Solve
              </div>
            </div>
          </div>

          {/* Scenario Buttons */}
          <ScenarioButtons />

          {/* AWS Step Functions 6-Parallel Worker Bar */}
          <div className="pt-1 border-t border-slate-700/40">
            <div className="flex items-center justify-between mb-1.5">
              <span className="text-[10px] font-semibold uppercase tracking-widest text-slate-400 flex items-center gap-1">
                <Cpu className="w-3 h-3 text-amber-400" />
                Step Functions · 6× Map
              </span>
              {lastRun && (
                <span className="text-[10px] font-semibold text-emerald-300">
                  {lastRun.winner_worker} Won
                </span>
              )}
            </div>
            <div className="grid grid-cols-6 gap-1">
              {activeWorkers.map((w) => {
                const isDone = w.status === 'DONE';
                const isRun = w.status === 'RUNNING';
                const bg = w.is_naive
                  ? isDone
                    ? 'bg-red-500/80 border-red-300 text-white'
                    : 'bg-red-500/20 border-red-400/40 text-red-200'
                  : w.is_winner
                    ? 'bg-emerald-400 border-emerald-200 text-slate-950'
                    : isDone
                      ? 'bg-emerald-500/55 border-emerald-300/60 text-white'
                      : isRun
                        ? 'bg-amber-500/40 border-amber-300/60 text-amber-100 animate-pulse'
                        : 'bg-slate-800/80 border-slate-700 text-slate-400';

                return (
                  <div
                    key={w.worker_id}
                    title={`${w.worker_id} (${w.label}): churn ${w.churn}, warmth ${w.warmth_score}`}
                    className={`h-7 rounded-md border flex flex-col items-center justify-center text-[9px] font-bold transition-all ${bg}`}
                  >
                    <span>{w.is_naive ? 'NV' : w.worker_id}</span>
                  </div>
                );
              })}
            </div>
            <p className="text-[10px] text-slate-400 mt-1.5 leading-snug">
              {isSolving
                ? 'Running parallel simulated annealing Lambdas (O(k) delta cost)...'
                : lastRun
                  ? `Delta moved ${lastRun.delta_churn} guests vs ${lastRun.naive_churn} naive (Worker 4).`
                  : 'Worker 4 computes unconstrained naive baseline (W_churn = 0).'}
            </p>
          </div>

          {/* Moved Guests Feed (Hero Delta Proof) */}
          <AnimatePresence mode="popLayout">
            {lastRun && lastRun.moved_guests.length > 0 && (
              <motion.div
                initial={{ opacity: 0, height: 0 }}
                animate={{ opacity: 1, height: 'auto' }}
                exit={{ opacity: 0, height: 0 }}
                className="pt-1 border-t border-slate-700/40 space-y-1.5"
              >
                <div className="text-[10px] font-semibold uppercase tracking-widest text-emerald-300 flex items-center gap-1">
                  <CheckCircle2 className="w-3 h-3" />
                  Minimal-Churn Moves ({lastRun.moved_guests.length})
                </div>
                <div className="space-y-1 max-h-32 overflow-y-auto hud-scroll pr-0.5">
                  {lastRun.moved_guests.slice(0, 8).map((m, idx) => (
                    <div
                      key={`${m.guest_id}-${idx}`}
                      className="rounded-lg bg-emerald-500/10 border border-emerald-400/25 px-2 py-1 text-[10px]"
                    >
                      <div className="flex items-center justify-between font-semibold text-emerald-100">
                        <span className="truncate">{m.name}</span>
                        <span className="text-emerald-300 shrink-0 ml-1">
                          {m.from_table} → {m.to_table}
                        </span>
                      </div>
                      <div className="text-[9px] text-slate-400 truncate">{m.reason}</div>
                    </div>
                  ))}
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </motion.aside>

        {/* Right Floating Table Inspector (only visible when a table is clicked) */}
        <AnimatePresence>
          {selectedTable && (
            <motion.aside
              initial={{ x: 24, opacity: 0 }}
              animate={{ x: 0, opacity: 1 }}
              exit={{ x: 24, opacity: 0 }}
              className="pointer-events-auto glass-panel rounded-2xl p-3.5 w-[240px] max-h-[68vh] overflow-y-auto hud-scroll self-start"
            >
              <div className="flex items-start justify-between mb-2">
                <div>
                  <h3 className="text-sm font-bold text-white">
                    {selectedTable.id} · {selectedTable.label}
                  </h3>
                  <p className="text-[10px] text-slate-400">
                    {selectedTable.wheelchair_ok ? '♿ Ramp OK · ' : ''}
                    {selectedGuests.length}/{selectedTable.capacity} seated
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setSelectedTableId(null)}
                  className="p-1 rounded-lg hover:bg-slate-800 text-slate-400 hover:text-white cursor-pointer"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>
              <div className="space-y-1">
                {selectedGuests.map((g) => (
                  <div
                    key={g.id}
                    className="rounded-lg bg-slate-950/55 border border-slate-800 px-2 py-1 flex items-center justify-between text-[10px]"
                  >
                    <span className="text-slate-100 truncate">
                      {g.wheelchair ? '♿ ' : ''}
                      {g.name}
                    </span>
                    <span
                      className={`text-[9px] px-1.5 py-0.5 rounded-full font-semibold shrink-0 ml-1 ${
                        g.tier === 'senior'
                          ? 'bg-amber-500/20 text-amber-300'
                          : g.tier === 'wheelchair'
                            ? 'bg-sky-500/20 text-sky-300'
                            : g.tier === 'rsvp_new'
                              ? 'bg-violet-500/20 text-violet-300'
                              : 'bg-slate-700/60 text-slate-300'
                      }`}
                    >
                      {g.tier === 'rsvp_new' ? 'NEW' : g.tier}
                    </span>
                  </div>
                ))}
              </div>
            </motion.aside>
          )}
        </AnimatePresence>
      </div>

      {/* Bottom Bar: Color Legend + Viral Naive Toggle + Camera Director */}
      <div className="flex items-end justify-between gap-3 flex-wrap">
        {/* Color Discipline Legend */}
        <div className="pointer-events-auto glass-pill rounded-xl px-3 py-1.5 hidden lg:flex items-center gap-3 text-[10px] font-medium text-slate-300">
          <span className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-amber-400" /> Warm / Senior
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-sky-400" /> Ramp / Cold
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-emerald-400" /> Delta Move
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-red-400" /> Conflict / Naive
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-violet-400" /> Late RSVP
          </span>
        </div>

        {/* Center Hero Toggle */}
        <div className="pointer-events-auto mx-auto lg:mx-0">
          <NaiveToggle />
        </div>

        {/* Camera Director Presets */}
        <div className="pointer-events-auto">
          <CameraBar />
        </div>
      </div>

      {/* Toast Notification */}
      <AnimatePresence>
        {toast && (
          <motion.div
            key={toast.id}
            initial={{ y: -20, opacity: 0 }}
            animate={{ y: 0, opacity: 1 }}
            exit={{ y: -20, opacity: 0 }}
            className={`fixed top-16 left-1/2 -translate-x-1/2 z-40 px-4 py-1.5 rounded-full text-xs font-semibold border backdrop-blur-md shadow-xl ${
              toast.tone === 'emerald'
                ? 'bg-emerald-950/90 border-emerald-400/60 text-emerald-100'
                : toast.tone === 'cyan'
                  ? 'bg-sky-950/90 border-sky-400/60 text-sky-100'
                  : toast.tone === 'crimson'
                    ? 'bg-red-950/90 border-red-400/60 text-red-100'
                    : toast.tone === 'violet'
                      ? 'bg-violet-950/90 border-violet-400/60 text-violet-100'
                      : 'bg-amber-950/90 border-amber-400/60 text-amber-100'
            }`}
          >
            {toast.text}
          </motion.div>
        )}
      </AnimatePresence>

      {/* Hover Raycast Guest Tooltip Card */}
      {hoveredGuest && (
        <div
          style={{
            left: Math.min(window.innerWidth - 230, hoveredGuest.screenX + 14),
            top: Math.max(12, hoveredGuest.screenY - 12),
          }}
          className="fixed z-50 pointer-events-none glass-panel rounded-xl px-3 py-2 w-[215px] border border-slate-600/60"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-bold text-white truncate">
              {hoveredGuest.guest.wheelchair ? '♿ ' : ''}
              {hoveredGuest.guest.name}
            </span>
            <span className="text-[10px] font-mono text-amber-300">{hoveredGuest.tableId}</span>
          </div>
          <div className="text-[10px] text-slate-300 mt-0.5">{hoveredGuest.guest.group_name}</div>
          <div className="flex items-center justify-between text-[10px] text-slate-400 mt-1 pt-1 border-t border-slate-700/60">
            <span>Warmth: {hoveredGuest.effectiveWarmth}/100</span>
            <span>Age {hoveredGuest.guest.age}</span>
          </div>
          {hoveredGuest.guest.note && (
            <div className="text-[9.5px] text-emerald-300 mt-1 italic">{hoveredGuest.guest.note}</div>
          )}
        </div>
      )}
    </div>
  );
}

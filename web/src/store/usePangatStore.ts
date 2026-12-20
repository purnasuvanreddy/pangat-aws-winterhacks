import { create } from 'zustand';
import type {
  CameraPreset,
  ConflictState,
  Guest,
  RunResult,
  VenuePlan,
  WorkerCandidate,
} from '../types/pangat';
import {
  buildDemoPlan,
  computePlanMetrics,
  runLocalMockSolve,
} from '../mock/generatePresets';

const API_URL = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/+$/, '') || '';

export interface HoveredGuestInfo {
  guest: Guest;
  tableId: string;
  tableLabel: string;
  effectiveWarmth: number;
  screenX: number;
  screenY: number;
}

export interface PangatStore {
  apiMode: 'mock' | 'live';
  apiUrl: string;
  preset: 'demo' | 'demo400';
  plan: VenuePlan;
  prevAssignments: Record<string, string>;
  lastRun: RunResult | null;
  activeWorkers: WorkerCandidate[];
  isSolving: boolean;
  isExporting: boolean;
  showNaiveChaos: boolean;
  viewMode: '3d' | '2d';
  webglFailed: boolean;
  cameraPreset: CameraPreset;
  arcBurstKey: number;
  heaterSputterTime: number;
  conflictArcSnapKey: number;
  hoveredGuest: HoveredGuestInfo | null;
  selectedTableId: string | null;
  conflictModal: ConflictState;
  toast: { id: number; tone: 'emerald' | 'amber' | 'cyan' | 'crimson' | 'violet'; text: string } | null;

  // Actions
  initPlan: (preset?: 'demo' | 'demo400') => Promise<void>;
  setViewMode: (mode: '3d' | '2d') => void;
  setWebglFailed: (failed: boolean) => void;
  setCameraPreset: (preset: CameraPreset) => void;
  setShowNaiveChaos: (show: boolean) => void;
  setHoveredGuest: (info: HoveredGuestInfo | null) => void;
  setSelectedTableId: (tableId: string | null) => void;
  pushToast: (tone: 'emerald' | 'amber' | 'cyan' | 'crimson' | 'violet', text: string) => void;
  dismissConflict: (reload: boolean) => Promise<void>;

  // Scenarios
  triggerSolve: (mode: 'initial' | 'delta') => Promise<void>;
  killHeater2: () => Promise<void>;
  addLateRsvp: () => Promise<void>;
  addRivalConflict: () => Promise<void>;
  triggerSimulated409: () => void;
  exportTableCard: (format?: 'html' | 'csv') => Promise<void>;
  resetScenario: () => Promise<void>;
}

const DEFAULT_WORKERS: WorkerCandidate[] = [
  { worker_id: 'W0', label: 'Ultra-low churn', seed: 11, w_churn: 250, alpha_w: 1.0, alpha_g: 1.0, hard_conflicts: 0, warmth_score: 0, churn: 0, cost: 0, is_naive: false, is_winner: false, status: 'QUEUED' },
  { worker_id: 'W1', label: 'Balanced ★', seed: 23, w_churn: 120, alpha_w: 1.5, alpha_g: 1.0, hard_conflicts: 0, warmth_score: 0, churn: 0, cost: 0, is_naive: false, is_winner: false, status: 'QUEUED' },
  { worker_id: 'W2', label: 'Max Warmth', seed: 37, w_churn: 60, alpha_w: 2.0, alpha_g: 1.2, hard_conflicts: 0, warmth_score: 0, churn: 0, cost: 0, is_naive: false, is_winner: false, status: 'QUEUED' },
  { worker_id: 'W3', label: 'Keep Families', seed: 53, w_churn: 180, alpha_w: 1.0, alpha_g: 2.0, hard_conflicts: 0, warmth_score: 0, churn: 0, cost: 0, is_naive: false, is_winner: false, status: 'QUEUED' },
  { worker_id: 'W4', label: 'NAIVE BASELINE', seed: 71, w_churn: 0, alpha_w: 1.0, alpha_g: 1.0, hard_conflicts: 0, warmth_score: 0, churn: 0, cost: 0, is_naive: true, is_winner: false, status: 'QUEUED' },
  { worker_id: 'W5', label: 'Diversified', seed: 89, w_churn: 150, alpha_w: 1.3, alpha_g: 1.3, hard_conflicts: 0, warmth_score: 0, churn: 0, cost: 0, is_naive: false, is_winner: false, status: 'QUEUED' },
];

function sleep(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

const initialPlan = buildDemoPlan('demo');

export const usePangatStore = create<PangatStore>((set, get) => ({
  apiMode: API_URL ? 'live' : 'mock',
  apiUrl: API_URL,
  preset: 'demo',
  plan: initialPlan,
  prevAssignments: { ...initialPlan.assignments },
  lastRun: null,
  activeWorkers: DEFAULT_WORKERS,
  isSolving: false,
  isExporting: false,
  showNaiveChaos: false,
  viewMode: '3d',
  webglFailed: false,
  cameraPreset: 'aerial',
  arcBurstKey: 0,
  heaterSputterTime: 0,
  conflictArcSnapKey: 0,
  hoveredGuest: null,
  selectedTableId: null,
  conflictModal: {
    open: false,
    expectedVersion: 1,
    actualVersion: 2,
    message: '',
  },
  toast: null,

  pushToast: (tone, text) => {
    const id = Date.now();
    set({ toast: { id, tone, text } });
    setTimeout(() => {
      if (get().toast?.id === id) set({ toast: null });
    }, 3600);
  },

  setViewMode: (mode) => set({ viewMode: mode }),
  setWebglFailed: (failed) =>
    set({
      webglFailed: failed,
      viewMode: failed ? '2d' : get().viewMode,
    }),
  setCameraPreset: (preset) => set({ cameraPreset: preset }),
  setShowNaiveChaos: (show) => {
    set({ showNaiveChaos: show });
    if (show && !get().lastRun) {
      // Seed an immediate comparison so the chaos toggle always works on first click!
      const plan = get().plan;
      const { run } = runLocalMockSolve(plan, 'delta', get().prevAssignments);
      set({ lastRun: run, activeWorkers: run.candidates, arcBurstKey: get().arcBurstKey + 1 });
    }
  },
  setHoveredGuest: (info) => set({ hoveredGuest: info }),
  setSelectedTableId: (tableId) => set({ selectedTableId: tableId }),

  initPlan: async (preset = get().preset) => {
    if (API_URL) {
      try {
        const res = await fetch(`${API_URL}/plans/${preset}`);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data: VenuePlan = await res.json();
        set({
          preset,
          plan: data,
          prevAssignments: { ...data.assignments },
          lastRun: null,
          showNaiveChaos: false,
          activeWorkers: DEFAULT_WORKERS,
          apiMode: 'live',
        });
        get().pushToast('emerald', `Loaded live AWS plan ${preset} (v${data.version})`);
        return;
      } catch {
        get().pushToast('amber', 'Live API unreachable — falling back to mock demoPlan');
      }
    }

    const demo = buildDemoPlan(preset);
    set({
      preset,
      plan: demo,
      prevAssignments: { ...demo.assignments },
      lastRun: null,
      showNaiveChaos: false,
      activeWorkers: DEFAULT_WORKERS,
      cameraPreset: 'aerial',
      heaterSputterTime: 0,
      selectedTableId: null,
    });
    get().pushToast(
      'amber',
      preset === 'demo400'
        ? 'Loaded 400-guest stress preset (40 tables · InstancedMesh)'
        : 'Loaded 180-guest Jaipur winter reception',
    );
  },

  triggerSolve: async (mode) => {
    if (get().isSolving) return;
    const { plan, prevAssignments } = get();
    set({
      isSolving: true,
      activeWorkers: DEFAULT_WORKERS.map((w) => ({ ...w, status: 'RUNNING' })),
    });

    if (API_URL && get().apiMode === 'live') {
      try {
        const startRes = await fetch(`${API_URL}/plans/${plan.id}/solve`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ mode, expected_version: plan.version }),
        });

        if (startRes.status === 409) {
          const err = await startRes.json();
          set({
            isSolving: false,
            conflictModal: {
              open: true,
              expectedVersion: plan.version,
              actualVersion: plan.version + 1,
              message: err.message || 'Co-planner saved a newer version.',
            },
          });
          return;
        }

        if (!startRes.ok) throw new Error(`HTTP ${startRes.status}`);
        const { run_id } = await startRes.json();

        // Poll GET /plans/{id}/runs/{r} every 700ms per Page 6 contract
        for (let attempt = 0; attempt < 40; attempt++) {
          await sleep(700);
          const pollRes = await fetch(`${API_URL}/plans/${plan.id}/runs/${run_id}`);
          if (!pollRes.ok) continue;
          const runData: RunResult = await pollRes.json();
          if (runData.candidates?.length) {
            set({ activeWorkers: runData.candidates });
          }
          if (runData.status === 'DONE') {
            const refreshedRes = await fetch(`${API_URL}/plans/${plan.id}`);
            const refreshedPlan: VenuePlan = refreshedRes.ok ? await refreshedRes.json() : plan;
            const hadConflicts = plan.metrics.rival_violations > 0;
            set({
              plan: refreshedPlan,
              prevAssignments: { ...plan.assignments },
              lastRun: runData,
              activeWorkers: runData.candidates,
              isSolving: false,
              showNaiveChaos: false,
              arcBurstKey: get().arcBurstKey + 1,
              conflictArcSnapKey: hadConflicts ? get().conflictArcSnapKey + 1 : get().conflictArcSnapKey,
            });
            get().pushToast(
              'emerald',
              `Step Functions solved: ${runData.delta_churn} moved vs ${runData.naive_churn} naive`,
            );
            return;
          }
        }
        throw new Error('Solve polling timed out');
      } catch (e) {
        console.warn('Live solve failed, using mock fallback', e);
        get().pushToast('amber', 'API solve failed — showing local simulated run');
      }
    }

    // Animated mock 6-worker Step Functions fan-out
    const staggerOrder = [0, 3, 5, 2, 1, 4];
    const { nextAssignments, run } = runLocalMockSolve(plan, mode, prevAssignments);
    const hadConflicts = plan.metrics.rival_violations > 0;

    for (let step = 0; step < staggerOrder.length; step++) {
      await sleep(180);
      const doneIdx = staggerOrder[step];
      set((state) => ({
        activeWorkers: state.activeWorkers.map((w, idx) =>
          idx === doneIdx ? { ...run.candidates[idx], status: 'DONE' } : w,
        ),
      }));
    }

    const updatedPlan: VenuePlan = {
      ...plan,
      version: plan.version + 1,
      assignments: nextAssignments,
      updated_at: new Date().toISOString(),
    };
    updatedPlan.metrics = {
      ...computePlanMetrics(updatedPlan),
      solve_ms: run.solve_ms,
    };

    set({
      plan: updatedPlan,
      prevAssignments: { ...plan.assignments },
      lastRun: run,
      activeWorkers: run.candidates,
      isSolving: false,
      showNaiveChaos: false,
      arcBurstKey: get().arcBurstKey + 1,
      conflictArcSnapKey: hadConflicts ? get().conflictArcSnapKey + 1 : get().conflictArcSnapKey,
    });

    get().pushToast(
      'emerald',
      `Solved via ${run.winner_worker}: ${run.delta_churn} moved vs ${run.naive_churn} naive (${(run.solve_ms / 1000).toFixed(2)}s)`,
    );
  },

  killHeater2: async () => {
    const plan = get().plan;
    const isCurrentlyOn = plan.tables.some((t) => t.heater_id === 'H2' && t.heater_on);
    const nextHeaterOn = !isCurrentlyOn;

    if (API_URL && get().apiMode === 'live') {
      try {
        const res = await fetch(`${API_URL}/plans/${plan.id}`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            expected_version: plan.version,
            patch: { action: 'toggle_heater', heater_id: 'H2', heater_on: nextHeaterOn },
          }),
        });
        if (res.status === 409) {
          const err = await res.json();
          set({
            conflictModal: {
              open: true,
              expectedVersion: plan.version,
              actualVersion: plan.version + 1,
              message: err.message || 'Co-planner saved a newer version.',
            },
          });
          return;
        }
      } catch {
        // fallback locally
      }
    }

    const updatedTables = plan.tables.map((t) =>
      t.heater_id === 'H2' ? { ...t, heater_on: nextHeaterOn } : t,
    );
    const updatedPlan: VenuePlan = {
      ...plan,
      version: plan.version + 1,
      tables: updatedTables,
      updated_at: new Date().toISOString(),
    };
    updatedPlan.metrics = computePlanMetrics(updatedPlan);

    set({
      plan: updatedPlan,
      cameraPreset: nextHeaterOn ? 'aerial' : 'heater2',
      heaterSputterTime: nextHeaterOn ? 0 : performance.now(),
    });

    if (!nextHeaterOn) {
      get().pushToast('cyan', 'Heater #2 died! Zone B plunging to 8°C — run Delta Re-Solve!');
      // Cinematic choreography: swoop to Heater #2, then pull back slightly after 1.9s
      setTimeout(() => {
        if (get().cameraPreset === 'heater2') {
          set({ cameraPreset: 'aerial' });
        }
      }, 2200);
    } else {
      get().pushToast('amber', 'Heater #2 reignited — Zone B warming to 16°C');
    }
  },

  addLateRsvp: async () => {
    const plan = get().plan;
    if (API_URL && get().apiMode === 'live') {
      try {
        const res = await fetch(`${API_URL}/plans/${plan.id}`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            expected_version: plan.version,
            patch: { action: 'add_late_rsvp' },
          }),
        });
        if (res.status === 409) {
          const err = await res.json();
          set({
            conflictModal: {
              open: true,
              expectedVersion: plan.version,
              actualVersion: err.actual_version ?? plan.version + 1,
              message: err.message || 'Co-planner saved a newer version.',
            },
          });
          return;
        }
        if (res.ok) {
          const updated: VenuePlan = await res.json();
          set({ plan: updated });
          get().pushToast('violet', '+4 Late RSVP wheelchair guests saved to DynamoDB! Click Delta Solve');
          return;
        }
      } catch {
        // fallback locally
      }
    }

    const baseIdx = plan.guests.length + 1;
    const names = [
      'Aaji Parvati',
      'Tauji Bhanwar',
      'Mausi Meenakshi',
      'Nitin (Wheelchair)',
    ];
    const newGuests: Guest[] = names.map((nm, i) => ({
      id: `G${String(baseIdx + i).padStart(3, '0')}`,
      name: nm,
      group_id: 'GRP99',
      group_name: 'Late RSVP VIPs',
      tier: 'rsvp_new',
      age: i < 3 ? 72 + i * 2 : 44,
      wheelchair: true,
      warmth_need: 0.94,
      is_new_rsvp: true,
      note: 'Late RSVP — requires wheelchair ramp + warmth',
    }));

    // Assign tentatively to lawn draft table T13/T14 to surface hard conflict immediately
    const nextAssignments = { ...plan.assignments };
    const lawnIds = ['T13', 'T14', 'T15', 'T16'];
    newGuests.forEach((g, idx) => {
      nextAssignments[g.id] = lawnIds[idx % lawnIds.length];
    });

    const updatedPlan: VenuePlan = {
      ...plan,
      version: plan.version + 1,
      guests: [...plan.guests, ...newGuests],
      assignments: nextAssignments,
      updated_at: new Date().toISOString(),
    };
    updatedPlan.metrics = computePlanMetrics(updatedPlan);

    set({ plan: updatedPlan });
    get().pushToast('violet', '+4 Late RSVP wheelchair guests arrived at Lawn! Click Delta Solve');
  },

  addRivalConflict: async () => {
    const plan = get().plan;
    if (API_URL && get().apiMode === 'live') {
      try {
        const res = await fetch(`${API_URL}/plans/${plan.id}`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            expected_version: plan.version,
            patch: { action: 'add_rival_conflict', guest_a: 'G005', guest_b: 'G018', move_together: true },
          }),
        });
        if (res.status === 409) {
          const err = await res.json();
          set({
            conflictModal: {
              open: true,
              expectedVersion: plan.version,
              actualVersion: err.actual_version ?? plan.version + 1,
              message: err.message || 'Co-planner saved a newer version.',
            },
          });
          return;
        }
        if (res.ok) {
          const updated: VenuePlan = await res.json();
          set({ plan: updated });
          get().pushToast('crimson', 'Rival Uncle Conflict saved to DynamoDB! Rajesh & Vikram paired');
          return;
        }
      } catch {
        // fallback locally
      }
    }

    // Put Rajesh Uncle (G005) and Vikram Uncle (G018) at the same Patio table T07 to trigger crimson arc!
    const nextAssignments = { ...plan.assignments };
    const gA = plan.guests.find((g) => g.id === 'G005');
    const gB = plan.guests.find((g) => g.id === 'G018');
    if (gA && gB) {
      const targetTable = nextAssignments[gA.id] || 'T07';
      nextAssignments[gB.id] = targetTable;
    }

    const updatedPlan: VenuePlan = {
      ...plan,
      version: plan.version + 1,
      assignments: nextAssignments,
      updated_at: new Date().toISOString(),
    };
    updatedPlan.metrics = computePlanMetrics(updatedPlan);

    set({ plan: updatedPlan });
    get().pushToast('crimson', 'Rival Uncle Conflict! Rajesh & Vikram placed at the same table');
  },

  triggerSimulated409: () => {
    const v = get().plan.version;
    set({
      conflictModal: {
        open: true,
        expectedVersion: v,
        actualVersion: v + 1,
        message: 'Co-planner saved a newer version (DynamoDB ConditionExpression blocked overwrite).',
      },
    });
  },

  dismissConflict: async (reload) => {
    set({
      conflictModal: {
        open: false,
        expectedVersion: get().plan.version,
        actualVersion: get().plan.version,
        message: '',
      },
    });
    if (reload) {
      await get().initPlan(get().preset);
      get().pushToast('emerald', 'Reloaded latest version safely — zero edits lost');
    }
  },

  exportTableCard: async (format = 'html') => {
    set({ isExporting: true });
    const plan = get().plan;

    if (API_URL && get().apiMode === 'live') {
      try {
        const res = await fetch(`${API_URL}/plans/${plan.id}/export`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ format }),
        });
        if (res.ok) {
          const { url } = await res.json();
          window.open(url, '_blank', 'noopener,noreferrer');
          set({ isExporting: false });
          get().pushToast('emerald', 'Opened S3 presigned printable table card (15m TTL)');
          return;
        }
      } catch {
        // fallback to client download
      }
    }

    // Standalone client-side printable HTML preview
    const byTable = new Map<string, Guest[]>();
    plan.tables.forEach((t) => byTable.set(t.id, []));
    plan.guests.forEach((g) => {
      const tid = plan.assignments[g.id];
      if (tid && byTable.has(tid)) byTable.get(tid)!.push(g);
    });

    const cards = plan.tables
      .map((t) => {
        const rows = (byTable.get(t.id) || [])
          .map(
            (g) =>
              `<li><strong>${g.name}</strong> ${g.wheelchair ? '♿' : ''} <span style="color:#64748b">(${g.group_name})</span></li>`,
          )
          .join('');
        return `<div style="border:1px solid #d4af37;border-radius:10px;padding:12px;background:#fffdf7;page-break-inside:avoid;">
          <h3 style="margin:0 0 6px;color:#78350f;">${t.id} · ${t.label} ${t.wheelchair_ok ? '♿ Ramp' : ''}</h3>
          <p style="margin:0 0 8px;font-size:12px;color:#92400e;">Zone: ${t.zone} · Warmth: ${t.heater_on || t.zone === 'pavilion' ? t.base_warmth : 25}/100</p>
          <ul style="margin:0;padding-left:18px;font-size:13px;line-height:1.5;">${rows}</ul>
        </div>`;
      })
      .join('');

    const html = `<!doctype html><html><head><meta charset="utf-8"/><title>Pangat Printable Table Cards</title></head>
      <body style="font-family:system-ui,sans-serif;background:#faf5e8;padding:24px;">
        <h1 style="margin:0 0 4px;color:#451a03;">${plan.title} — Printable Table Cards</h1>
        <p style="margin:0 0 18px;color:#78350f;">Version v${plan.version} · ${plan.guests.length} guests · Hard Conflicts: ${plan.metrics.hard_conflicts} · Warmth: ${plan.metrics.warmth_score}/100</p>
        <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:14px;">${cards}</div>
      </body></html>`;

    const blob = new Blob([html], { type: 'text/html' });
    const url = URL.createObjectURL(blob);
    window.open(url, '_blank', 'noopener,noreferrer');
    setTimeout(() => URL.revokeObjectURL(url), 60000);
    set({ isExporting: false });
    get().pushToast('emerald', 'Generated printable table-card sheet (mock S3 export)');
  },

  resetScenario: async () => {
    await get().initPlan(get().preset);
  },
}));

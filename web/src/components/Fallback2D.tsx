import { useMemo } from 'react';
import { usePangatStore } from '../store/usePangatStore';
import { getEffectiveWarmth } from '../mock/generatePresets';

export function Fallback2D() {
  const plan = usePangatStore((s) => s.plan);
  const lastRun = usePangatStore((s) => s.lastRun);
  const showNaiveChaos = usePangatStore((s) => s.showNaiveChaos);
  const selectedTableId = usePangatStore((s) => s.selectedTableId);
  const setSelectedTableId = usePangatStore((s) => s.setSelectedTableId);
  const webglFailed = usePangatStore((s) => s.webglFailed);

  const heater2On = plan.tables.some((t) => t.heater_id === 'H2' && t.heater_on);

  const tableMap = useMemo(() => new Map(plan.tables.map((t) => [t.id, t])), [plan.tables]);

  const occupancy = useMemo(() => {
    const occ: Record<string, number> = {};
    plan.tables.forEach((t) => (occ[t.id] = 0));
    Object.values(plan.assignments).forEach((tid) => {
      if (occ[tid] !== undefined) occ[tid]++;
    });
    return occ;
  }, [plan.tables, plan.assignments]);

  const conflictTables = useMemo(() => {
    const set = new Set<string>();
    plan.constraints.forEach((c) => {
      const a = plan.assignments[c.guest_a];
      const b = plan.assignments[c.guest_b];
      if (a && b && a === b) set.add(a);
    });
    return set;
  }, [plan.constraints, plan.assignments]);

  // Coordinate mapping from 3D world (x: -13..19, z: -6..6) -> SVG (0..1000, 0..520)
  const isLarge = plan.id === 'demo400';
  const mapX = (x: number) => (isLarge ? ((x + 14.5) / 36.5) * 920 + 40 : ((x + 12) / 28) * 920 + 40);
  const mapY = (z: number) => ((z + 6) / 12) * 380 + 70;

  const arcs = showNaiveChaos ? lastRun?.naive_moved_guests || [] : lastRun?.moved_guests || [];

  return (
    <div className="w-full h-full flex items-center justify-center bg-[#060913] relative p-4 pt-20 pb-20">
      {webglFailed && (
        <div className="absolute top-16 left-1/2 -translate-x-1/2 z-20 px-3 py-1 rounded-full bg-amber-500/20 border border-amber-400/50 text-amber-200 text-[11px] font-medium">
          WebGL unavailable — switched automatically to interactive 2D SVG plan
        </div>
      )}

      <div className="glass-panel rounded-3xl p-4 w-full max-w-5xl aspect-[16/9] max-h-full relative overflow-hidden">
        <svg viewBox="0 0 1000 520" className="w-full h-full">
          {/* Zone A: Indoor Pavilion */}
          <rect
            x="24"
            y="48"
            width={isLarge ? 295 : 290}
            height="424"
            rx="18"
            fill="rgba(245, 158, 11, 0.08)"
            stroke="rgba(245, 158, 11, 0.45)"
            strokeWidth="1.5"
          />
          <text x="170" y="34" textAnchor="middle" fill="#fcd34d" fontSize="13" fontWeight="700">
            ZONE A · INDOOR PAVILION (22°C)
          </text>

          {/* Wheelchair Ramp Lane */}
          <rect
            x={isLarge ? 326 : 322}
            y="48"
            width="28"
            height="424"
            rx="8"
            fill="rgba(56, 189, 248, 0.16)"
            stroke="rgba(56, 189, 248, 0.5)"
            strokeDasharray="6 4"
          />
          <text
            x={isLarge ? 340 : 336}
            y="260"
            textAnchor="middle"
            fill="#7dd3fc"
            fontSize="11"
            fontWeight="700"
            transform={`rotate(-90 ${isLarge ? 340 : 336} 260)`}
          >
            ♿ WHEELCHAIR RAMP LANE
          </text>

          {/* Zone B: Heated Patio */}
          <rect
            x={isLarge ? 362 : 358}
            y="48"
            width={isLarge ? 305 : 296}
            height="424"
            rx="18"
            fill={heater2On ? 'rgba(249, 115, 22, 0.08)' : 'rgba(56, 189, 248, 0.12)'}
            stroke={heater2On ? 'rgba(249, 115, 22, 0.45)' : 'rgba(56, 189, 248, 0.65)'}
            strokeWidth="1.5"
          />
          <text
            x={isLarge ? 515 : 506}
            y="34"
            textAnchor="middle"
            fill={heater2On ? '#fdba74' : '#7dd3fc'}
            fontSize="13"
            fontWeight="700"
          >
            ZONE B · HEATED PATIO ({heater2On ? '16°C' : '8°C · H2 OFF!'})
          </text>

          {/* Zone C: Open Draft Lawn */}
          <rect
            x={isLarge ? 678 : 668}
            y="48"
            width={isLarge ? 298 : 308}
            height="424"
            rx="18"
            fill="rgba(56, 189, 248, 0.07)"
            stroke="rgba(56, 189, 248, 0.35)"
            strokeWidth="1.5"
          />
          <text
            x={isLarge ? 827 : 822}
            y="34"
            textAnchor="middle"
            fill="#93c5fd"
            fontSize="13"
            fontWeight="700"
          >
            ZONE C · OPEN DRAFT LAWN (8°C)
          </text>

          {/* Parabolic SVG arcs */}
          {arcs.map((m, i) => {
            const fromT = tableMap.get(m.from_table);
            const toT = tableMap.get(m.to_table);
            if (!fromT || !toT || fromT.id === toT.id) return null;
            const x1 = mapX(fromT.x);
            const y1 = mapY(fromT.z);
            const x2 = mapX(toT.x);
            const y2 = mapY(toT.z);
            const cx = (x1 + x2) / 2;
            const cy = Math.min(y1, y2) - (showNaiveChaos ? 40 + (i % 7) * 18 : 75 + (i % 3) * 20);
            return (
              <path
                key={`${m.guest_id}-${i}`}
                d={`M ${x1} ${y1} Q ${cx} ${cy} ${x2} ${y2}`}
                fill="none"
                stroke={showNaiveChaos ? 'rgba(239,68,68,0.42)' : '#10b981'}
                strokeWidth={showNaiveChaos ? 1.2 : 2.8}
                strokeLinecap="round"
              />
            );
          })}

          {/* Tables */}
          {plan.tables.map((t) => {
            const cx = mapX(t.x);
            const cy = mapY(t.z);
            const eff = getEffectiveWarmth(t);
            const isConflict = conflictTables.has(t.id);
            const isSelected = selectedTableId === t.id;
            const stroke = isConflict
              ? '#ef4444'
              : isSelected
                ? '#f59e0b'
                : t.wheelchair_ok
                  ? '#38bdf8'
                  : eff >= 65
                    ? '#f59e0b'
                    : '#60a5fa';
            const fill = isConflict
              ? 'rgba(127, 29, 29, 0.85)'
              : t.zone === 'pavilion'
                ? 'rgba(120, 53, 15, 0.72)'
                : eff >= 60
                  ? 'rgba(51, 65, 85, 0.78)'
                  : 'rgba(12, 74, 110, 0.58)';
            const r = isLarge ? 18 : 29;

            return (
              <g
                key={t.id}
                onClick={() => setSelectedTableId(isSelected ? null : t.id)}
                style={{ cursor: 'pointer' }}
              >
                <circle cx={cx} cy={cy} r={r} fill={fill} stroke={stroke} strokeWidth={isSelected || isConflict ? 3 : 2} />
                <text
                  x={cx}
                  y={cy - 2}
                  textAnchor="middle"
                  fill="#f8fafc"
                  fontSize={isLarge ? '9' : '11'}
                  fontWeight="700"
                >
                  {t.id} {t.wheelchair_ok ? '♿' : ''}
                </text>
                <text
                  x={cx}
                  y={cy + (isLarge ? 9 : 12)}
                  textAnchor="middle"
                  fill="#cbd5e1"
                  fontSize={isLarge ? '7.5' : '9.5'}
                >
                  {occupancy[t.id] || 0}/{t.capacity}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}

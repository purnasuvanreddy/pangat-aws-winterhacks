import { useMemo, useRef } from 'react';
import { useFrame } from '@react-three/fiber';
import { Html, Line } from '@react-three/drei';
import * as THREE from 'three';
import type {
  MovedGuest,
  RivalConstraint,
  VenueTable,
} from '../types/pangat';

interface Arcs3DProps {
  tables: VenueTable[];
  deltaMoves: MovedGuest[];
  naiveMoves: MovedGuest[];
  showNaiveChaos: boolean;
  arcBurstKey: number;
  constraints: RivalConstraint[];
  assignments: Record<string, string>;
}

interface DeltaArcItemProps {
  move: MovedGuest;
  start: THREE.Vector3;
  end: THREE.Vector3;
  index: number;
  burstKey: number;
}

function DeltaArcItem({ start, end, index, burstKey }: DeltaArcItemProps) {
  const orbRef = useRef<THREE.Mesh>(null);
  const trailRef = useRef<THREE.Mesh>(null);
  const ringRef = useRef<THREE.Mesh>(null);
  const startClockRef = useRef<number | null>(null);
  const prevBurstRef = useRef<number>(burstKey);

  const { curve, tubeGeo, height } = useMemo(() => {
    const dist = start.distanceTo(end);
    const h = Math.max(2.6, Math.min(6.4, dist * 0.42 + (index % 3) * 0.45));
    const mid = start.clone().lerp(end, 0.5);
    mid.y = h;
    const c = new THREE.QuadraticBezierCurve3(start, mid, end);
    const geo = new THREE.TubeGeometry(c, 36, 0.055, 8, false);
    return { curve: c, tubeGeo: geo, height: h };
  }, [start, end, index]);

  useFrame((state) => {
    if (prevBurstRef.current !== burstKey) {
      prevBurstRef.current = burstKey;
      startClockRef.current = state.clock.elapsedTime;
    }
    if (startClockRef.current === null) {
      startClockRef.current = state.clock.elapsedTime;
    }

    const elapsed = state.clock.elapsedTime - startClockRef.current;
    // Stagger 80ms apart per blueprint spec!
    const delay = index * 0.08;
    const duration = 1.45;
    const localT = elapsed - delay;

    // Loop smoothly after settling so OBS video always catches active motion
    const cycleT = localT < 0 ? 0 : localT <= duration ? localT / duration : ((elapsed - delay) % 3.4) / duration;
    const t = Math.min(1, Math.max(0, cycleT));
    const eased = 1 - Math.pow(1 - t, 3);

    if (orbRef.current) {
      const p = curve.getPoint(eased);
      orbRef.current.position.copy(p);
      orbRef.current.visible = localT >= 0;
      const pulse = 1.0 + Math.sin(state.clock.elapsedTime * 8 + index) * 0.16;
      orbRef.current.scale.setScalar(t < 0.99 ? pulse : 0.72);
    }

    if (trailRef.current) {
      const trailT = Math.max(0, eased - 0.08);
      trailRef.current.position.copy(curve.getPoint(trailT));
      trailRef.current.visible = localT >= 0 && t < 0.98;
    }

    // Spring ring ripple on landing chair/table
    if (ringRef.current) {
      const isLanding = t >= 0.85 || (localT > duration && (localT - duration) % 3.4 < 0.9);
      ringRef.current.visible = isLanding && height > 0;
      if (isLanding) {
        const rip = Math.min(1, ((localT - duration * 0.85) % 3.4) / 0.85);
        const s = 0.65 + Math.max(0, rip) * 1.45;
        ringRef.current.scale.set(s, s, 1);
        const mat = ringRef.current.material as THREE.MeshBasicMaterial;
        mat.opacity = Math.max(0, (1 - Math.max(0, rip)) * 0.85);
      }
    }
  });

  return (
    <group>
      {/* Glowing emerald parabolic ribbon tube */}
      <mesh geometry={tubeGeo}>
        <meshBasicMaterial
          color={[0.08, 1.5, 0.88]}
          transparent
          opacity={0.78}
          depthWrite={false}
          toneMapped={false}
        />
      </mesh>

      {/* Leading glowing emerald orb */}
      <mesh ref={orbRef}>
        <sphereGeometry args={[0.17, 14, 14]} />
        <meshBasicMaterial color={[0.25, 2.2, 1.3]} toneMapped={false} />
      </mesh>

      {/* Trailing glow orb */}
      <mesh ref={trailRef}>
        <sphereGeometry args={[0.11, 10, 10]} />
        <meshBasicMaterial
          color="#10b981"
          transparent
          opacity={0.55}
          depthWrite={false}
          toneMapped={false}
        />
      </mesh>

      {/* Landing spring ripple ring */}
      <mesh
        ref={ringRef}
        position={[end.x, 0.06, end.z]}
        rotation={[-Math.PI / 2, 0, 0]}
        visible={false}
      >
        <ringGeometry args={[0.72, 0.94, 28]} />
        <meshBasicMaterial
          color="#34d399"
          transparent
          opacity={0.75}
          depthWrite={false}
          toneMapped={false}
        />
      </mesh>
    </group>
  );
}

/**
 * Renders 190+ red tangled naive baseline chaos arcs in ONE LineSegments draw call
 * so switching to Worker 4 Naive stays locked at 60 FPS!
 */
function NaiveChaosArcs({
  tables,
  moves,
}: {
  tables: VenueTable[];
  moves: MovedGuest[];
}) {
  const matRef = useRef<THREE.LineBasicMaterial>(null);

  const chaosGeo = useMemo(() => {
    const tableMap = new Map(tables.map((t) => [t.id, t]));
    const segments = 12;
    const verts: number[] = [];

    moves.forEach((m, i) => {
      const fromT = tableMap.get(m.from_table);
      const toT = tableMap.get(m.to_table);
      if (!fromT || !toT || fromT.id === toT.id) return;

      const s = new THREE.Vector3(
        fromT.x + ((i % 7) - 3) * 0.14,
        1.05,
        fromT.z + ((i % 5) - 2) * 0.14,
      );
      const e = new THREE.Vector3(
        toT.x + (((i + 3) % 7) - 3) * 0.14,
        1.05,
        toT.z + (((i + 2) % 5) - 2) * 0.14,
      );
      const mid = s.clone().lerp(e, 0.5);
      mid.y = 2.0 + (i % 9) * 0.48 + s.distanceTo(e) * 0.18;
      mid.x += Math.sin(i * 1.9) * 1.1;
      mid.z += Math.cos(i * 2.3) * 1.1;

      const curve = new THREE.QuadraticBezierCurve3(s, mid, e);
      const pts = curve.getPoints(segments);
      for (let j = 0; j < pts.length - 1; j++) {
        verts.push(pts[j].x, pts[j].y, pts[j].z);
        verts.push(pts[j + 1].x, pts[j + 1].y, pts[j + 1].z);
      }
    });

    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(verts, 3));
    return g;
  }, [tables, moves]);

  useFrame((state) => {
    if (matRef.current) {
      matRef.current.opacity = 0.5 + Math.sin(state.clock.elapsedTime * 5.0) * 0.16;
    }
  });

  return (
    <lineSegments geometry={chaosGeo}>
      <lineBasicMaterial
        ref={matRef}
        color="#ef4444"
        transparent
        opacity={0.58}
        depthWrite={false}
        blending={THREE.AdditiveBlending}
      />
    </lineSegments>
  );
}

/**
 * Pulsing crimson jagged/dashed arc for rival-uncle separate violations
 */
function RivalConflictArcs({
  tables,
  constraints,
  assignments,
}: {
  tables: VenueTable[];
  constraints: RivalConstraint[];
  assignments: Record<string, string>;
}) {
  const tableMap = useMemo(() => new Map(tables.map((t) => [t.id, t])), [tables]);

  const activeConflicts = useMemo(() => {
    return constraints
      .map((c) => {
        const ta = assignments[c.guest_a];
        const tb = assignments[c.guest_b];
        if (!ta || !tb || ta !== tb) return null;
        const table = tableMap.get(ta);
        if (!table) return null;
        return { constraint: c, table };
      })
      .filter((x): x is { constraint: RivalConstraint; table: VenueTable } => x !== null);
  }, [constraints, assignments, tableMap]);

  if (activeConflicts.length === 0) return null;

  return (
    <group>
      {activeConflicts.map(({ constraint, table }) => (
        <ConflictBolt key={constraint.id} table={table} label={constraint.label} />
      ))}
    </group>
  );
}

function ConflictBolt({ table, label }: { table: VenueTable; label: string }) {
  const groupRef = useRef<THREE.Group>(null);
  const points = useMemo<[number, number, number][]>(() => {
    const pts: [number, number, number][] = [];
    for (let i = 0; i <= 10; i++) {
      const t = i / 10;
      const x = table.x + (t - 0.5) * 1.6;
      const y = 1.2 + Math.sin(t * Math.PI) * 2.1 + (i % 2 === 0 ? 0.14 : -0.14);
      const z = table.z + (i % 2 === 0 ? -0.16 : 0.16);
      pts.push([x, y, z]);
    }
    return pts;
  }, [table.x, table.z]);

  useFrame((state) => {
    if (groupRef.current) {
      const s = 1 + Math.sin(state.clock.elapsedTime * 9.0) * 0.08;
      groupRef.current.scale.set(1, s, 1);
    }
  });

  return (
    <group ref={groupRef}>
      <Line
        points={points}
        color="#ff2e4c"
        lineWidth={3}
        dashed
        dashSize={0.28}
        gapSize={0.14}
        toneMapped={false}
      />
      <Html position={[table.x, 3.65, table.z]} center distanceFactor={19} zIndexRange={[20, 0]}>
        <div className="px-2.5 py-1 rounded-full bg-red-600/90 border border-red-300/80 text-white text-[10px] font-bold tracking-wide whitespace-nowrap shadow-lg shadow-red-900/60 animate-pulse">
          ⚡ {label}
        </div>
      </Html>
    </group>
  );
}

export function Arcs3D({
  tables,
  deltaMoves,
  naiveMoves,
  showNaiveChaos,
  arcBurstKey,
  constraints,
  assignments,
}: Arcs3DProps) {
  const tableMap = useMemo(() => new Map(tables.map((t) => [t.id, t])), [tables]);

  const validDelta = useMemo(() => {
    return deltaMoves
      .map((m) => {
        const fromT = tableMap.get(m.from_table);
        const toT = tableMap.get(m.to_table);
        const start = fromT
          ? new THREE.Vector3(fromT.x, 1.05, fromT.z)
          : new THREE.Vector3(-12.5, 1.1, 0);
        if (!toT || (fromT && fromT.id === toT.id)) return null;
        return { move: m, start, end: new THREE.Vector3(toT.x, 1.05, toT.z) };
      })
      .filter((x): x is { move: MovedGuest; start: THREE.Vector3; end: THREE.Vector3 } => x !== null);
  }, [deltaMoves, tableMap]);

  return (
    <group>
      {/* Hero Emerald Parabolic Delta Arcs */}
      {!showNaiveChaos &&
        validDelta.map((item, idx) => (
          <DeltaArcItem
            key={`${arcBurstKey}-${item.move.guest_id}-${idx}`}
            move={item.move}
            start={item.start}
            end={item.end}
            index={idx}
            burstKey={arcBurstKey}
          />
        ))}

      {/* Viral Moment: 190+ Red Naive Chaos Arcs */}
      {showNaiveChaos && <NaiveChaosArcs tables={tables} moves={naiveMoves} />}

      {/* Pulsing Crimson Rival-Uncle Conflict Arcs */}
      <RivalConflictArcs
        tables={tables}
        constraints={constraints}
        assignments={assignments}
      />
    </group>
  );
}

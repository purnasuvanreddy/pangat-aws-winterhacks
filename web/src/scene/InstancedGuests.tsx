import { useEffect, useMemo, useRef } from 'react';
import { ThreeEvent, useFrame } from '@react-three/fiber';
import * as THREE from 'three';
import type { Guest, GuestTier, VenueTable } from '../types/pangat';
import { getEffectiveWarmth } from '../mock/generatePresets';
import type { HoveredGuestInfo } from '../store/usePangatStore';

const TIER_COLORS: Record<GuestTier, string> = {
  senior: '#f59e0b', // Amber = Senior
  wheelchair: '#38bdf8', // Cyan = Wheelchair
  family: '#e2e8f0', // White/Slate = Family
  rsvp_new: '#a78bfa', // Violet = Newly Arrived RSVP
};

interface SeatedSlot {
  guest: Guest;
  table: VenueTable;
  seatIndex: number;
  x: number;
  z: number;
  angle: number;
}

interface InstancedGuestsProps {
  tables: VenueTable[];
  guests: Guest[];
  assignments: Record<string, string>;
  onHoverGuest: (info: HoveredGuestInfo | null) => void;
}

export function InstancedGuests({
  tables,
  guests,
  assignments,
  onHoverGuest,
}: InstancedGuestsProps) {
  const chairsRef = useRef<THREE.InstancedMesh>(null);
  const bodiesRef = useRef<THREE.InstancedMesh>(null);
  const headsRef = useRef<THREE.InstancedMesh>(null);

  const slots = useMemo<SeatedSlot[]>(() => {
    const tableMap = new Map(tables.map((t) => [t.id, t]));
    const seatCounter = new Map<string, number>();
    const out: SeatedSlot[] = [];

    for (const guest of guests) {
      const tid = assignments[guest.id];
      const table = tableMap.get(tid);
      if (!table) continue;
      const idx = seatCounter.get(tid) || 0;
      seatCounter.set(tid, idx + 1);
      const count = Math.max(table.capacity, idx + 1);
      const angle = (idx / count) * Math.PI * 2;
      const radius = 1.08 + (idx >= table.capacity ? 0.24 : 0);
      out.push({
        guest,
        table,
        seatIndex: idx,
        x: table.x + Math.cos(angle) * radius,
        z: table.z + Math.sin(angle) * radius,
        angle,
      });
    }
    return out;
  }, [tables, guests, assignments]);

  // Fixed max capacity so Three.js never reallocates GPU buffers when +4 RSVPs arrive
  const maxInstances = Math.max(slots.length + 24, 420);

  const dummy = useMemo(() => new THREE.Object3D(), []);
  const colorTmp = useMemo(() => new THREE.Color(), []);

  useEffect(() => {
    const chairs = chairsRef.current;
    const bodies = bodiesRef.current;
    const heads = headsRef.current;
    if (!chairs || !bodies || !heads) return;

    const zero = new THREE.Matrix4().makeScale(0, 0, 0);

    for (let i = 0; i < maxInstances; i++) {
      if (i >= slots.length) {
        chairs.setMatrixAt(i, zero);
        bodies.setMatrixAt(i, zero);
        heads.setMatrixAt(i, zero);
        continue;
      }

      const s = slots[i];
      // Chair slightly outside guest
      const chairDist = 1.2;
      dummy.position.set(
        s.table.x + Math.cos(s.angle) * chairDist,
        0.24,
        s.table.z + Math.sin(s.angle) * chairDist,
      );
      dummy.rotation.set(0, -s.angle, 0);
      dummy.scale.set(1, 1, 1);
      dummy.updateMatrix();
      chairs.setMatrixAt(i, dummy.matrix);
      chairs.setColorAt(
        i,
        colorTmp.set(s.guest.wheelchair ? '#0284c7' : '#334155'),
      );

      // Guest torso capsule
      dummy.position.set(s.x, 0.56, s.z);
      dummy.rotation.set(0, -s.angle, 0);
      dummy.scale.setScalar(s.guest.is_new_rsvp ? 1.15 : 1.0);
      dummy.updateMatrix();
      bodies.setMatrixAt(i, dummy.matrix);
      bodies.setColorAt(i, colorTmp.set(TIER_COLORS[s.guest.tier]));

      // Guest head sphere
      dummy.position.set(s.x, s.guest.is_new_rsvp ? 0.94 : 0.89, s.z);
      dummy.scale.setScalar(s.guest.is_new_rsvp ? 1.12 : 1.0);
      dummy.updateMatrix();
      heads.setMatrixAt(i, dummy.matrix);
      heads.setColorAt(
        i,
        colorTmp.set(
          s.guest.tier === 'wheelchair'
            ? '#7dd3fc'
            : s.guest.tier === 'rsvp_new'
              ? '#c4b5fd'
              : '#fde68a',
        ),
      );
    }

    chairs.count = slots.length;
    bodies.count = slots.length;
    heads.count = slots.length;

    chairs.instanceMatrix.needsUpdate = true;
    bodies.instanceMatrix.needsUpdate = true;
    heads.instanceMatrix.needsUpdate = true;
    if (chairs.instanceColor) chairs.instanceColor.needsUpdate = true;
    if (bodies.instanceColor) bodies.instanceColor.needsUpdate = true;
    if (heads.instanceColor) heads.instanceColor.needsUpdate = true;
    bodies.computeBoundingSphere();
    heads.computeBoundingSphere();
  }, [slots, maxInstances, dummy, colorTmp]);

  // Subtle breathing sway for live courtyard feel
  useFrame((state) => {
    const heads = headsRef.current;
    if (!heads || slots.length === 0) return;
    const t = state.clock.elapsedTime;
    // Gently bob only the first ~30 heads / VIPs to stay ultra-cheap
    const limit = Math.min(slots.length, 48);
    for (let i = 0; i < limit; i++) {
      const s = slots[i];
      if (s.guest.tier === 'family' && i % 2 === 1) continue;
      const bob = Math.sin(t * 2.4 + i * 0.9) * 0.025;
      dummy.position.set(s.x, (s.guest.is_new_rsvp ? 0.94 : 0.89) + bob, s.z);
      dummy.rotation.set(0, 0, 0);
      dummy.scale.setScalar(s.guest.is_new_rsvp ? 1.12 : 1.0);
      dummy.updateMatrix();
      heads.setMatrixAt(i, dummy.matrix);
    }
    heads.instanceMatrix.needsUpdate = true;
  });

  const handlePointerMove = (e: ThreeEvent<PointerEvent>) => {
    e.stopPropagation();
    const idx = e.instanceId;
    if (idx === undefined || !slots[idx]) return;
    const s = slots[idx];
    document.body.style.cursor = 'pointer';
    onHoverGuest({
      guest: s.guest,
      tableId: s.table.id,
      tableLabel: s.table.label,
      effectiveWarmth: getEffectiveWarmth(s.table),
      screenX: e.clientX,
      screenY: e.clientY,
    });
  };

  const handlePointerOut = () => {
    document.body.style.cursor = 'auto';
    onHoverGuest(null);
  };

  return (
    <group>
      {/* Draw call 1: Chairs */}
      <instancedMesh ref={chairsRef} args={[undefined, undefined, maxInstances]}>
        <boxGeometry args={[0.22, 0.44, 0.22]} />
        <meshStandardMaterial color="#ffffff" roughness={0.65} metalness={0.25} />
      </instancedMesh>

      {/* Draw call 2: Guest bodies (raycast target for hover tooltip) */}
      <instancedMesh
        ref={bodiesRef}
        args={[undefined, undefined, maxInstances]}
        onPointerMove={handlePointerMove}
        onPointerOut={handlePointerOut}
      >
        <capsuleGeometry args={[0.105, 0.24, 6, 10]} />
        <meshStandardMaterial color="#ffffff" roughness={0.42} metalness={0.12} />
      </instancedMesh>

      {/* Draw call 3: Guest heads */}
      <instancedMesh
        ref={headsRef}
        args={[undefined, undefined, maxInstances]}
        onPointerMove={handlePointerMove}
        onPointerOut={handlePointerOut}
      >
        <sphereGeometry args={[0.095, 10, 10]} />
        <meshStandardMaterial color="#ffffff" roughness={0.48} metalness={0.08} />
      </instancedMesh>
    </group>
  );
}

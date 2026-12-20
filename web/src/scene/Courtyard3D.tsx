import { useEffect, useMemo, useRef } from 'react';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { Html, OrbitControls } from '@react-three/drei';
import { Bloom, EffectComposer } from '@react-three/postprocessing';
import type { OrbitControls as OrbitControlsImpl } from 'three-stdlib';
import * as THREE from 'three';
import { usePangatStore } from '../store/usePangatStore';
import { FairyLights } from './FairyLights';
import { ThermalHeaters } from './ThermalShader';
import { Tables3D } from './Tables3D';
import { InstancedGuests } from './InstancedGuests';
import { Arcs3D } from './Arcs3D';
import type { CameraPreset } from '../types/pangat';

const CAMERA_TARGETS: Record<
  Exclude<CameraPreset, 'orbit'>,
  { pos: [number, number, number]; target: [number, number, number] }
> = {
  aerial: { pos: [1.5, 13.5, 18.8], target: [1.5, 0.2, 0.0] },
  pavilion: { pos: [-9.8, 7.6, 9.8], target: [-6.4, 0.6, 0.0] },
  heater2: { pos: [4.6, 4.9, 7.8], target: [2.4, 1.2, 0.2] },
};

function CameraDirector() {
  const cameraPreset = usePangatStore((s) => s.cameraPreset);
  const { camera } = useThree();
  const controlsRef = useRef<OrbitControlsImpl>(null);
  const targetVec = useMemo(() => new THREE.Vector3(), []);
  const posVec = useMemo(() => new THREE.Vector3(), []);

  useFrame((state, delta) => {
    const controls = controlsRef.current;
    if (!controls) return;
    const dt = Math.min(delta, 0.05);

    if (cameraPreset === 'orbit') {
      const a = state.clock.elapsedTime * 0.16;
      posVec.set(1.5 + Math.sin(a) * 20.5, 11.4 + Math.sin(a * 0.5) * 1.4, Math.cos(a) * 17.5);
      targetVec.set(1.5, 0.5, 0);
      camera.position.lerp(posVec, dt * 1.5);
      controls.target.lerp(targetVec, dt * 2.0);
      controls.update();
      return;
    }

    const cfg = CAMERA_TARGETS[cameraPreset];
    posVec.set(...cfg.pos);
    targetVec.set(...cfg.target);
    camera.position.lerp(posVec, dt * 2.4);
    controls.target.lerp(targetVec, dt * 2.8);
    controls.update();
  });

  return (
    <OrbitControls
      ref={controlsRef}
      makeDefault
      enableDamping
      dampingFactor={0.08}
      minDistance={6}
      maxDistance={38}
      maxPolarAngle={Math.PI * 0.46}
      minPolarAngle={0.22}
    />
  );
}

function CourtyardArchitecture({ isLargePreset, heater2On }: { isLargePreset: boolean; heater2On: boolean }) {
  const pavW = isLargePreset ? 10.6 : 8.2;
  const pavCenterX = isLargePreset ? -7.8 : -6.4;
  const patioW = isLargePreset ? 11.8 : 7.8;
  const patioCenterX = isLargePreset ? 3.2 : 2.3;
  const lawnW = isLargePreset ? 12.2 : 7.8;
  const lawnCenterX = isLargePreset ? 15.6 : 10.8;
  const depth = isLargePreset ? 11.6 : 9.4;

  return (
    <group>
      {/* Infinite midnight courtyard apron */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[2, -0.06, 0]}>
        <planeGeometry args={[90, 90]} />
        <meshStandardMaterial color="#070c1a" roughness={0.95} metalness={0.05} />
      </mesh>

      {/* Subtle architectural floor grid lines */}
      <gridHelper args={[56, 28, '#1e293b', '#0f172a']} position={[2, -0.03, 0]} />

      {/* ZONE A: Indoor Warm Pavilion (22°C) */}
      <group position={[pavCenterX, 0, 0]}>
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.0, 0]}>
          <planeGeometry args={[pavW, depth]} />
          <meshStandardMaterial color="#2b1f16" roughness={0.82} metalness={0.1} />
        </mesh>
        {/* Warm sandstone border */}
        <mesh position={[0, 0.03, -depth / 2]}>
          <boxGeometry args={[pavW, 0.08, 0.16]} />
          <meshStandardMaterial color="#d97706" emissive="#92400e" emissiveIntensity={0.45} />
        </mesh>
        <mesh position={[0, 0.03, depth / 2]}>
          <boxGeometry args={[pavW, 0.08, 0.16]} />
          <meshStandardMaterial color="#d97706" emissive="#92400e" emissiveIntensity={0.45} />
        </mesh>
        {/* Rajasthani Pavilion back columns & scalloped arch beam */}
        {[-0.44, -0.15, 0.15, 0.44].map((f, i) => (
          <mesh key={i} position={[pavW * f, 2.2, -depth / 2 + 0.12]}>
            <cylinderGeometry args={[0.16, 0.21, 4.4, 12]} />
            <meshStandardMaterial color="#92400e" roughness={0.55} metalness={0.18} />
          </mesh>
        ))}
        <mesh position={[0, 4.45, -depth / 2 + 0.12]}>
          <boxGeometry args={[pavW - 0.1, 0.36, 0.45]} />
          <meshStandardMaterial color="#78350f" roughness={0.6} />
        </mesh>
        {/* Warm overhead pavilion glow strip */}
        <mesh position={[0, 4.22, -depth / 2 + 0.22]}>
          <boxGeometry args={[pavW - 0.6, 0.06, 0.12]} />
          <meshBasicMaterial color={[1.6, 1.0, 0.3]} toneMapped={false} />
        </mesh>
        <pointLight position={[0, 4.0, 0]} intensity={3.2} distance={14} decay={2} color="#f59e0b" />
        <Html position={[0, 5.15, -depth / 2 + 0.2]} center distanceFactor={24} zIndexRange={[5, 0]}>
          <div className="px-2.5 py-0.5 rounded-full bg-amber-500/20 border border-amber-400/50 text-amber-200 text-[10px] font-semibold tracking-wider uppercase whitespace-nowrap backdrop-blur-md">
            Zone A · Indoor Pavilion · 22°C
          </div>
        </Html>
      </group>

      {/* Cyan Wheelchair Ramp Lane separating Zone A & Zone B */}
      <group position={[pavCenterX + pavW / 2 + 0.55, 0.015, 0]}>
        <mesh rotation={[-Math.PI / 2, 0, 0]}>
          <planeGeometry args={[1.0, depth + 0.4]} />
          <meshStandardMaterial
            color="#0c4a6e"
            emissive="#0ea5e9"
            emissiveIntensity={0.42}
            transparent
            opacity={0.78}
          />
        </mesh>
        <Html position={[0, 0.4, depth / 2 + 0.65]} center distanceFactor={20} zIndexRange={[5, 0]}>
          <div className="px-2 py-0.5 rounded-full bg-sky-500/25 border border-sky-400/60 text-sky-200 text-[9px] font-semibold whitespace-nowrap backdrop-blur-sm">
            ♿ Ramp Lane
          </div>
        </Html>
      </group>

      {/* ZONE B: Heated Patio (16°C -> 8°C when Heater #2 dies) */}
      <group position={[patioCenterX, 0, 0]}>
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.0, 0]}>
          <planeGeometry args={[patioW, depth]} />
          <meshStandardMaterial
            color={heater2On ? '#1e202c' : '#0f2238'}
            roughness={0.86}
            metalness={0.12}
          />
        </mesh>
        <Html position={[0, 5.05, -depth / 2 + 0.2]} center distanceFactor={24} zIndexRange={[5, 0]}>
          <div
            className={`px-2.5 py-0.5 rounded-full text-[10px] font-semibold tracking-wider uppercase whitespace-nowrap border backdrop-blur-md transition-colors ${
              heater2On
                ? 'bg-orange-500/20 border-orange-400/50 text-orange-200'
                : 'bg-sky-500/25 border-sky-400/70 text-sky-100 animate-pulse'
            }`}
          >
            Zone B · Heated Patio · {heater2On ? '16°C' : '8°C (H2 OFF)'}
          </div>
        </Html>
      </group>

      {/* ZONE C: Open Draft Lawn (8°C) */}
      <group position={[lawnCenterX, 0, 0]}>
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.0, 0]}>
          <planeGeometry args={[lawnW, depth]} />
          <meshStandardMaterial color="#0c1c2f" roughness={0.94} metalness={0.05} />
        </mesh>
        <mesh position={[0, 0.03, -depth / 2]}>
          <boxGeometry args={[lawnW, 0.08, 0.14]} />
          <meshStandardMaterial color="#38bdf8" emissive="#0284c7" emissiveIntensity={0.35} />
        </mesh>
        <Html position={[0, 5.05, -depth / 2 + 0.2]} center distanceFactor={24} zIndexRange={[5, 0]}>
          <div className="px-2.5 py-0.5 rounded-full bg-sky-500/20 border border-sky-400/45 text-sky-200 text-[10px] font-semibold tracking-wider uppercase whitespace-nowrap backdrop-blur-md">
            Zone C · Open Draft Lawn · 8°C
          </div>
        </Html>
      </group>
    </group>
  );
}

function SceneContent() {
  const plan = usePangatStore((s) => s.plan);
  const lastRun = usePangatStore((s) => s.lastRun);
  const showNaiveChaos = usePangatStore((s) => s.showNaiveChaos);
  const arcBurstKey = usePangatStore((s) => s.arcBurstKey);
  const selectedTableId = usePangatStore((s) => s.selectedTableId);
  const setSelectedTableId = usePangatStore((s) => s.setSelectedTableId);
  const setHoveredGuest = usePangatStore((s) => s.setHoveredGuest);

  const heater2On = useMemo(
    () => plan.tables.some((t) => t.heater_id === 'H2' && t.heater_on),
    [plan.tables],
  );

  const occupancy = useMemo(() => {
    const occ: Record<string, number> = {};
    plan.tables.forEach((t) => (occ[t.id] = 0));
    Object.values(plan.assignments).forEach((tid) => {
      if (occ[tid] !== undefined) occ[tid]++;
    });
    return occ;
  }, [plan.tables, plan.assignments]);

  const conflictTableIds = useMemo(() => {
    const set = new Set<string>();
    plan.constraints.forEach((c) => {
      const a = plan.assignments[c.guest_a];
      const b = plan.assignments[c.guest_b];
      if (a && b && a === b) set.add(a);
    });
    return set;
  }, [plan.constraints, plan.assignments]);

  const movedTableIds = useMemo(() => {
    const set = new Set<string>();
    if (!lastRun) return set;
    lastRun.moved_guests.forEach((m) => {
      if (m.from_table) set.add(m.from_table);
      if (m.to_table) set.add(m.to_table);
    });
    return set;
  }, [lastRun]);

  const dimUnmoved = Boolean(lastRun && !showNaiveChaos && movedTableIds.size > 0);

  return (
    <>
      <color attach="background" args={['#060913']} />
      <fog attach="fog" args={['#070b18', 26, 62]} />

      {/* Lighting */}
      <ambientLight intensity={0.42} color="#94a3b8" />
      <hemisphereLight args={['#1e3a8a', '#78350f', 0.45]} />
      <directionalLight position={[-12, 16, 10]} intensity={0.85} color="#fde68a" />
      <directionalLight position={[14, 10, -8]} intensity={0.5} color="#7dd3fc" />

      <FairyLights />
      <CourtyardArchitecture isLargePreset={plan.id === 'demo400'} heater2On={heater2On} />
      <ThermalHeaters heater2On={heater2On} isLargePreset={plan.id === 'demo400'} />

      <Tables3D
        tables={plan.tables}
        movedTableIds={movedTableIds}
        dimUnmoved={dimUnmoved}
        conflictTableIds={conflictTableIds}
        selectedTableId={selectedTableId}
        onSelectTable={(tid) => setSelectedTableId(selectedTableId === tid ? null : tid)}
        occupancy={occupancy}
      />

      <InstancedGuests
        tables={plan.tables}
        guests={plan.guests}
        assignments={plan.assignments}
        onHoverGuest={setHoveredGuest}
      />

      <Arcs3D
        tables={plan.tables}
        deltaMoves={lastRun?.moved_guests || []}
        naiveMoves={lastRun?.naive_moved_guests || []}
        showNaiveChaos={showNaiveChaos}
        arcBurstKey={arcBurstKey}
        constraints={plan.constraints}
        assignments={plan.assignments}
      />

      <CameraDirector />

      {/* Selective Bloom — luminanceThreshold > 1.1 guarantees crisp UI glow only on flames, bulbs & arcs */}
      <EffectComposer multisampling={0}>
        <Bloom
          mipmapBlur
          luminanceThreshold={1.1}
          intensity={0.58}
          radius={0.62}
        />
      </EffectComposer>
    </>
  );
}

export function Courtyard3D() {
  const setWebglFailed = usePangatStore((s) => s.setWebglFailed);
  const setSelectedTableId = usePangatStore((s) => s.setSelectedTableId);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    try {
      const testCanvas = document.createElement('canvas');
      const gl =
        testCanvas.getContext('webgl2') ||
        testCanvas.getContext('webgl') ||
        testCanvas.getContext('experimental-webgl');
      if (!gl) setWebglFailed(true);
    } catch {
      setWebglFailed(true);
    }
  }, [setWebglFailed]);

  return (
    <div ref={containerRef} className="w-full h-full relative">
      <Canvas
        dpr={[1, 2]}
        camera={{ position: [1.5, 13.5, 18.8], fov: 44, near: 0.2, far: 120 }}
        gl={{
          antialias: true,
          powerPreference: 'high-performance',
          toneMapping: THREE.ACESFilmicToneMapping,
          toneMappingExposure: 1.05,
        }}
        onPointerMissed={() => setSelectedTableId(null)}
        onCreated={({ gl }) => {
          gl.domElement.addEventListener('webglcontextlost', (e) => {
            e.preventDefault();
            setWebglFailed(true);
          });
        }}
      >
        <SceneContent />
      </Canvas>
    </div>
  );
}

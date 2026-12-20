import { useMemo, useRef } from 'react';
import { useFrame } from '@react-three/fiber';
import { Html } from '@react-three/drei';
import * as THREE from 'three';

const THERMAL_VERT = /* glsl */ `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const THERMAL_FRAG = /* glsl */ `
  uniform float uTime;
  uniform float uHeat; // 1.0 = warm amber (#F59E0B), 0.0 = icy frost blue (#38BDF8)
  varying vec2 vUv;

  void main() {
    vec2 centered = (vUv - 0.5) * 2.0;
    float dist = length(centered);
    if (dist > 1.0) discard;

    float pulse = 0.92 + 0.08 * sin(uTime * mix(1.4, 3.2, uHeat) - dist * 7.5);
    float ring = smoothstep(0.18, 0.0, abs(dist - (0.38 + 0.22 * fract(uTime * 0.22))));
    float core = pow(max(0.0, 1.0 - dist), mix(1.65, 2.05, uHeat));

    vec3 warmInner = vec3(0.98, 0.68, 0.12);
    vec3 warmOuter = vec3(0.96, 0.48, 0.04);
    vec3 coldInner = vec3(0.22, 0.74, 0.97);
    vec3 coldOuter = vec3(0.08, 0.42, 0.78);

    vec3 innerCol = mix(coldInner, warmInner, uHeat);
    vec3 outerCol = mix(coldOuter, warmOuter, uHeat);
    vec3 col = mix(outerCol, innerCol, core) + innerCol * ring * 0.25;

    float alpha = (core * 0.52 + ring * 0.16) * pulse * smoothstep(1.0, 0.62, dist);
    gl_FragColor = vec4(col, alpha);
  }
`;

interface PatioHeaterProps {
  id: string;
  label: string;
  position: [number, number, number];
  radius?: number;
  heaterOn: boolean;
  isFocusTarget?: boolean;
}

function PatioHeater({
  id,
  label,
  position,
  radius = 4.6,
  heaterOn,
  isFocusTarget = false,
}: PatioHeaterProps) {
  const heatRef = useRef(heaterOn ? 1 : 0);
  const flameRef = useRef<THREE.Mesh>(null);
  const glowLightRef = useRef<THREE.PointLight>(null);
  const emberRef = useRef<THREE.Points>(null);
  const smokeRef = useRef<THREE.Points>(null);
  const smokeBurstRef = useRef(0);
  const prevOnRef = useRef(heaterOn);

  const shaderMat = useMemo(
    () =>
      new THREE.ShaderMaterial({
        vertexShader: THERMAL_VERT,
        fragmentShader: THERMAL_FRAG,
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
        uniforms: {
          uTime: { value: 0 },
          uHeat: { value: heaterOn ? 1 : 0 },
        },
      }),
    [],
  );

  // Rising embers (when ON) / drifting icy mist (when OFF)
  const particleCount = 34;
  const { positions, phases } = useMemo(() => {
    const pos = new Float32Array(particleCount * 3);
    const ph = new Float32Array(particleCount);
    for (let i = 0; i < particleCount; i++) {
      const a = Math.random() * Math.PI * 2;
      const r = 0.2 + Math.random() * (radius * 0.58);
      pos[i * 3] = Math.cos(a) * r;
      pos[i * 3 + 1] = 0.2 + Math.random() * 2.4;
      pos[i * 3 + 2] = Math.sin(a) * r;
      ph[i] = Math.random() * Math.PI * 2;
    }
    return { positions: pos, phases: ph };
  }, [radius]);

  // Smoke puff particles triggered when heater dies
  const smokeCount = 18;
  const smokePositions = useMemo(() => {
    const arr = new Float32Array(smokeCount * 3);
    for (let i = 0; i < smokeCount; i++) {
      const a = (i / smokeCount) * Math.PI * 2;
      arr[i * 3] = Math.cos(a) * 0.15;
      arr[i * 3 + 1] = 2.05;
      arr[i * 3 + 2] = Math.sin(a) * 0.15;
    }
    return arr;
  }, []);

  const emberGeo = useMemo(() => {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    return g;
  }, [positions]);

  const smokeGeo = useMemo(() => {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(smokePositions, 3));
    return g;
  }, [smokePositions]);

  useFrame((state, delta) => {
    const dt = Math.min(delta, 0.05);
    const t = state.clock.elapsedTime;

    if (prevOnRef.current && !heaterOn) {
      smokeBurstRef.current = 1.0;
    }
    prevOnRef.current = heaterOn;

    const targetHeat = heaterOn ? 1.0 : 0.0;
    heatRef.current = THREE.MathUtils.lerp(heatRef.current, targetHeat, dt * 2.2);

    shaderMat.uniforms.uTime.value = t;
    shaderMat.uniforms.uHeat.value = heatRef.current;

    if (flameRef.current) {
      const sputter = heaterOn
        ? 0.9 + Math.sin(t * 14.0) * 0.1 + Math.cos(t * 23.0) * 0.06
        : Math.max(0.0, heatRef.current * (0.4 + Math.sin(t * 32.0) * 0.4));
      flameRef.current.scale.set(
        Math.max(0.001, sputter),
        Math.max(0.001, heatRef.current * sputter),
        Math.max(0.001, sputter),
      );
      flameRef.current.visible = heatRef.current > 0.03;
    }

    if (glowLightRef.current) {
      const warmCol = new THREE.Color('#f59e0b');
      const coldCol = new THREE.Color('#38bdf8');
      glowLightRef.current.color.lerpColors(coldCol, warmCol, heatRef.current);
      glowLightRef.current.intensity = THREE.MathUtils.lerp(1.4, 2.8, heatRef.current) *
        (heaterOn ? 0.94 + Math.sin(t * 9.0) * 0.06 : 1.0);
    }

    // Animate embers (rising) vs cold mist (slow lateral drift)
    if (emberRef.current) {
      const attr = emberRef.current.geometry.attributes.position as THREE.BufferAttribute;
      for (let i = 0; i < particleCount; i++) {
        let y = attr.getY(i);
        let x = attr.getX(i);
        let z = attr.getZ(i);
        if (heatRef.current > 0.4) {
          y += dt * (0.55 + (i % 5) * 0.12);
          x += Math.sin(t * 2.0 + phases[i]) * dt * 0.16;
          if (y > 2.8) {
            y = 0.25;
            const a = phases[i] + t;
            const r = 0.18 + ((i * 19) % 10) * 0.18;
            x = Math.cos(a) * r;
            z = Math.sin(a) * r;
          }
        } else {
          // Cold frost mist drifting low across patio
          y = THREE.MathUtils.lerp(y, 0.25 + (i % 4) * 0.16, dt * 1.4);
          x += dt * 0.35;
          if (x > radius * 0.72) x = -radius * 0.72;
        }
        attr.setXYZ(i, x, y, z);
      }
      attr.needsUpdate = true;
      const pMat = emberRef.current.material as THREE.PointsMaterial;
      pMat.color.set(heatRef.current > 0.45 ? '#fbbf24' : '#7dd3fc');
      pMat.size = heatRef.current > 0.45 ? 0.095 : 0.16;
      pMat.opacity = heatRef.current > 0.45 ? 0.85 : 0.48;
    }

    // Animate smoke puff burst when Heater #2 shuts off
    if (smokeRef.current) {
      smokeBurstRef.current = Math.max(0, smokeBurstRef.current - dt * 0.45);
      const visible = smokeBurstRef.current > 0.02;
      smokeRef.current.visible = visible;
      if (visible) {
        const progress = 1.0 - smokeBurstRef.current;
        const attr = smokeRef.current.geometry.attributes.position as THREE.BufferAttribute;
        for (let i = 0; i < smokeCount; i++) {
          const a = (i / smokeCount) * Math.PI * 2;
          const spread = 0.18 + progress * 1.6;
          attr.setXYZ(
            i,
            Math.cos(a) * spread,
            2.05 + progress * 1.7 + Math.sin(i * 1.7) * 0.15,
            Math.sin(a) * spread,
          );
        }
        attr.needsUpdate = true;
        (smokeRef.current.material as THREE.PointsMaterial).opacity = smokeBurstRef.current * 0.72;
      }
    }
  });

  return (
    <group position={position}>
      {/* Custom GLSL thermal ground shader */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.03, 0]} material={shaderMat}>
        <planeGeometry args={[radius * 2, radius * 2]} />
      </mesh>

      {/* Procedural brass/iron patio mushroom heater */}
      <mesh position={[0, 0.08, 0]}>
        <cylinderGeometry args={[0.34, 0.4, 0.16, 18]} />
        <meshStandardMaterial color="#1e293b" metalness={0.7} roughness={0.35} />
      </mesh>
      <mesh position={[0, 1.12, 0]}>
        <cylinderGeometry args={[0.06, 0.08, 2.0, 12]} />
        <meshStandardMaterial color="#475569" metalness={0.8} roughness={0.28} />
      </mesh>
      {/* Glass flame cage */}
      <mesh position={[0, 1.9, 0]}>
        <cylinderGeometry args={[0.17, 0.17, 0.44, 14]} />
        <meshStandardMaterial
          color={heaterOn ? '#fde68a' : '#38bdf8'}
          emissive={heaterOn ? '#f59e0b' : '#0ea5e9'}
          emissiveIntensity={heaterOn ? 0.65 : 0.35}
          transparent
          opacity={0.42}
          roughness={0.12}
        />
      </mesh>
      {/* Flame core (triggers selective Bloom when > 1.1!) */}
      <mesh ref={flameRef} position={[0, 1.9, 0]}>
        <coneGeometry args={[0.11, 0.38, 12]} />
        <meshBasicMaterial color={[2.4, 1.25, 0.25]} toneMapped={false} />
      </mesh>
      {/* Mushroom reflector hood */}
      <mesh position={[0, 2.26, 0]}>
        <coneGeometry args={[0.62, 0.26, 20]} />
        <meshStandardMaterial color="#334155" metalness={0.82} roughness={0.24} />
      </mesh>

      <pointLight
        ref={glowLightRef}
        position={[0, 2.0, 0]}
        intensity={2.6}
        distance={8.5}
        decay={2}
        color="#f59e0b"
      />

      {/* Embers / Cold Mist */}
      <points ref={emberRef} geometry={emberGeo}>
        <pointsMaterial
          color="#fbbf24"
          size={0.095}
          transparent
          opacity={0.85}
          depthWrite={false}
          blending={THREE.AdditiveBlending}
        />
      </points>

      {/* Smoke Puff on Shutoff */}
      <points ref={smokeRef} geometry={smokeGeo} visible={false}>
        <pointsMaterial
          color="#94a3b8"
          size={0.34}
          transparent
          opacity={0.0}
          depthWrite={false}
        />
      </points>

      {/* Compact world badge */}
      <Html position={[0, 2.95, 0]} center distanceFactor={22} zIndexRange={[10, 0]}>
        <div
          className={`px-2 py-0.5 rounded-full text-[10px] font-semibold tracking-wide whitespace-nowrap border backdrop-blur-md transition-colors ${
            heaterOn
              ? 'bg-amber-500/20 border-amber-400/50 text-amber-200'
              : 'bg-sky-500/25 border-sky-400/70 text-sky-100 animate-pulse'
          }`}
        >
          {id} · {heaterOn ? `${label} ON` : 'OFF → 8°C'}
          {isFocusTarget && !heaterOn ? ' ❄' : ''}
        </div>
      </Html>
    </group>
  );
}

interface ThermalHeatersProps {
  heater2On: boolean;
  isLargePreset: boolean;
}

export function ThermalHeaters({ heater2On, isLargePreset }: ThermalHeatersProps) {
  return (
    <group>
      <PatioHeater id="H1" label="16°C" position={[2.2, 0, -4.2]} radius={4.5} heaterOn={true} />
      <PatioHeater
        id="H2"
        label="Patio"
        position={[2.4, 0, 0.7]}
        radius={5.2}
        heaterOn={heater2On}
        isFocusTarget
      />
      {isLargePreset && (
        <PatioHeater id="H3" label="16°C" position={[-0.2, 0, 4.1]} radius={4.2} heaterOn={true} />
      )}
    </group>
  );
}

import { useMemo, useRef } from 'react';
import { useFrame } from '@react-three/fiber';
import * as THREE from 'three';

const SKY_VERT = /* glsl */ `
  varying vec3 vWorldPos;
  void main() {
    vec4 wp = modelMatrix * vec4(position, 1.0);
    vWorldPos = wp.xyz;
    gl_Position = projectionMatrix * viewMatrix * wp;
  }
`;

const SKY_FRAG = /* glsl */ `
  varying vec3 vWorldPos;
  void main() {
    float h = normalize(vWorldPos).y;
    vec3 horizon = vec3(0.08, 0.11, 0.24);
    vec3 mid = vec3(0.04, 0.06, 0.15);
    vec3 zenith = vec3(0.015, 0.022, 0.065);
    vec3 col = mix(horizon, mid, smoothstep(-0.08, 0.28, h));
    col = mix(col, zenith, smoothstep(0.28, 0.9, h));
    // Subtle Jaipur warm horizon glow on pavilion side (negative X)
    float pavGlow = smoothstep(0.6, -0.8, normalize(vWorldPos).x) * smoothstep(0.45, -0.05, h);
    col += vec3(0.14, 0.07, 0.02) * pavGlow * 0.45;
    gl_FragColor = vec4(col, 1.0);
  }
`;

const STRING_SPANS: Array<{ start: [number, number, number]; end: [number, number, number]; sag: number }> = [
  { start: [-11.5, 4.9, -4.6], end: [13.5, 4.6, -4.6], sag: 1.05 },
  { start: [-11.5, 4.9, 0.0], end: [13.5, 4.6, 0.0], sag: 1.15 },
  { start: [-11.5, 4.9, 4.6], end: [13.5, 4.6, 4.6], sag: 1.05 },
  { start: [-10.0, 4.8, -5.0], end: [4.0, 4.7, 5.0], sag: 1.2 },
  { start: [0.0, 4.7, -5.0], end: [14.0, 4.6, 5.0], sag: 1.2 },
];

export function FairyLights() {
  const bulbsRef = useRef<THREE.InstancedMesh>(null);
  const dummy = useMemo(() => new THREE.Object3D(), []);

  const skyMaterial = useMemo(
    () =>
      new THREE.ShaderMaterial({
        vertexShader: SKY_VERT,
        fragmentShader: SKY_FRAG,
        side: THREE.BackSide,
        depthWrite: false,
      }),
    [],
  );

  // Subtle starfield
  const starsGeo = useMemo(() => {
    const count = 420;
    const arr = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.random() * Math.PI * 0.44;
      const r = 46 + Math.random() * 14;
      arr[i * 3] = Math.sin(phi) * Math.cos(theta) * r;
      arr[i * 3 + 1] = Math.cos(phi) * r + 2;
      arr[i * 3 + 2] = Math.sin(phi) * Math.sin(theta) * r;
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(arr, 3));
    return g;
  }, []);

  // Build catenary curves + bulb rest positions
  const { cables, bulbData } = useMemo(() => {
    const cGeos: THREE.TubeGeometry[] = [];
    const bulbs: Array<{ x: number; y: number; z: number; phase: number; isMarigold: boolean }> = [];

    STRING_SPANS.forEach((span, spanIdx) => {
      const s = new THREE.Vector3(...span.start);
      const e = new THREE.Vector3(...span.end);
      const mid = s.clone().lerp(e, 0.5);
      mid.y -= span.sag;
      const curve = new THREE.QuadraticBezierCurve3(s, mid, e);
      cGeos.push(new THREE.TubeGeometry(curve, 24, 0.018, 4, false));

      const count = 24;
      for (let i = 1; i < count; i++) {
        const pt = curve.getPoint(i / count);
        bulbs.push({
          x: pt.x,
          y: pt.y - 0.08,
          z: pt.z,
          phase: spanIdx * 1.1 + i * 0.45,
          isMarigold: i % 3 === 0,
        });
      }
    });

    return { cables: cGeos, bulbData: bulbs };
  }, []);

  useFrame((state) => {
    if (!bulbsRef.current) return;
    const t = state.clock.elapsedTime;
    const marigold = new THREE.Color('#ff8c1a').multiplyScalar(1.35);
    const warmWhite = new THREE.Color('#fde68a').multiplyScalar(1.25);

    bulbData.forEach((b, i) => {
      const sway = Math.sin(t * 1.15 + b.phase) * 0.035;
      const twinkle = 0.88 + Math.sin(t * 3.1 + b.phase * 2.0) * 0.14;
      dummy.position.set(b.x + sway, b.y, b.z);
      const scale = (b.isMarigold ? 1.25 : 0.85) * twinkle;
      dummy.scale.setScalar(scale);
      dummy.updateMatrix();
      bulbsRef.current!.setMatrixAt(i, dummy.matrix);
      bulbsRef.current!.setColorAt(i, b.isMarigold ? marigold : warmWhite);
    });
    bulbsRef.current.instanceMatrix.needsUpdate = true;
    if (bulbsRef.current.instanceColor) bulbsRef.current.instanceColor.needsUpdate = true;
  });

  return (
    <group>
      {/* Midnight-indigo night sky gradient dome */}
      <mesh material={skyMaterial}>
        <sphereGeometry args={[68, 28, 18]} />
      </mesh>

      {/* Subtle starfield */}
      <points geometry={starsGeo}>
        <pointsMaterial color="#e2e8f0" size={0.18} transparent opacity={0.78} sizeAttenuation />
      </points>

      {/* Wooden / brass canopy poles */}
      {([
        [-11.5, -4.6],
        [-11.5, 4.6],
        [1.0, -4.6],
        [1.0, 4.6],
        [13.5, -4.6],
        [13.5, 4.6],
      ] as Array<[number, number]>).map(([x, z], idx) => (
        <mesh key={idx} position={[x, 2.35, z]}>
          <cylinderGeometry args={[0.06, 0.08, 4.7, 8]} />
          <meshStandardMaterial color="#3b2f2f" roughness={0.65} metalness={0.35} />
        </mesh>
      ))}

      {/* Catenary cables */}
      {cables.map((geo, i) => (
        <mesh key={i} geometry={geo}>
          <meshBasicMaterial color="#1f2937" />
        </mesh>
      ))}

      {/* Swaying instanced marigold fairy bulbs (emissive > 1.1 triggers Bloom) */}
      <instancedMesh ref={bulbsRef} args={[undefined, undefined, bulbData.length]}>
        <sphereGeometry args={[0.068, 8, 8]} />
        <meshBasicMaterial toneMapped={false} />
      </instancedMesh>
    </group>
  );
}

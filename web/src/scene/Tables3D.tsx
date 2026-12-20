import { useMemo } from 'react';
import { Html } from '@react-three/drei';
import type { VenueTable } from '../types/pangat';
import { getEffectiveWarmth } from '../mock/generatePresets';

interface Tables3DProps {
  tables: VenueTable[];
  movedTableIds: Set<string>;
  dimUnmoved: boolean;
  conflictTableIds: Set<string>;
  selectedTableId: string | null;
  onSelectTable: (tableId: string) => void;
  occupancy: Record<string, number>;
}

export function Tables3D({
  tables,
  movedTableIds,
  dimUnmoved,
  conflictTableIds,
  selectedTableId,
  onSelectTable,
  occupancy,
}: Tables3DProps) {
  const showLabels = tables.length <= 22;

  return (
    <group>
      {tables.map((table) => {
        const effWarmth = getEffectiveWarmth(table);
        const isConflict = conflictTableIds.has(table.id);
        const isMoved = movedTableIds.has(table.id);
        const isSelected = selectedTableId === table.id;
        const opacity = dimUnmoved && !isMoved && !isConflict && !isSelected ? 0.35 : 1.0;

        let ringColor = '#f59e0b'; // Warm amber
        if (isConflict) ringColor = '#ef4444';
        else if (isMoved && dimUnmoved) ringColor = '#10b981';
        else if (table.wheelchair_ok) ringColor = '#38bdf8';
        else if (effWarmth < 45) ringColor = '#38bdf8';

        const clothColor = isConflict
          ? '#451a1a'
          : table.zone === 'pavilion'
            ? '#fef3c7'
            : effWarmth >= 60
              ? '#f5e8c7'
              : '#cbd5e1';

        const occ = occupancy[table.id] || 0;

        return (
          <TableNode
            key={table.id}
            table={table}
            opacity={opacity}
            ringColor={ringColor}
            clothColor={clothColor}
            isConflict={isConflict}
            isMoved={isMoved && dimUnmoved}
            isSelected={isSelected}
            showLabel={showLabels || isSelected || isConflict}
            occupancy={occ}
            onSelect={() => onSelectTable(table.id)}
          />
        );
      })}
    </group>
  );
}

interface TableNodeProps {
  table: VenueTable;
  opacity: number;
  ringColor: string;
  clothColor: string;
  isConflict: boolean;
  isMoved: boolean;
  isSelected: boolean;
  showLabel: boolean;
  occupancy: number;
  onSelect: () => void;
}

function TableNode({
  table,
  opacity,
  ringColor,
  clothColor,
  isConflict,
  isMoved,
  isSelected,
  showLabel,
  occupancy,
  onSelect,
}: TableNodeProps) {
  const glowColor = useMemo(() => {
    if (isConflict) return '#ef4444';
    if (isMoved) return '#10b981';
    if (isSelected) return '#f59e0b';
    return ringColor;
  }, [isConflict, isMoved, isSelected, ringColor]);

  return (
    <group
      position={[table.x, 0, table.z]}
      onClick={(e) => {
        e.stopPropagation();
        onSelect();
      }}
    >
      {/* Soft baked contact shadow disc (zero heavy shadow maps!) */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.015, 0]}>
        <circleGeometry args={[1.18, 28]} />
        <meshBasicMaterial color="#020617" transparent opacity={0.48 * opacity} depthWrite={false} />
      </mesh>

      {/* Subtle thermal / status halo ring */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.028, 0]}>
        <ringGeometry args={[0.92, isSelected || isConflict ? 1.1 : 1.01, 32]} />
        <meshBasicMaterial
          color={glowColor}
          transparent
          opacity={(isSelected || isConflict || isMoved ? 0.92 : 0.48) * opacity}
          depthWrite={false}
          toneMapped={false}
        />
      </mesh>

      {/* Pedestal */}
      <mesh position={[0, 0.34, 0]}>
        <cylinderGeometry args={[0.14, 0.24, 0.68, 12]} />
        <meshStandardMaterial
          color="#334155"
          metalness={0.5}
          roughness={0.45}
          transparent={opacity < 1}
          opacity={opacity}
        />
      </mesh>

      {/* Table top draped cloth */}
      <mesh position={[0, 0.68, 0]}>
        <cylinderGeometry args={[0.84, 0.88, 0.14, 24]} />
        <meshStandardMaterial
          color={clothColor}
          roughness={0.78}
          metalness={0.05}
          transparent={opacity < 1}
          opacity={opacity}
        />
      </mesh>

      {/* Center marigold floral centerpiece */}
      <mesh position={[0, 0.8, 0]}>
        <cylinderGeometry args={[0.15, 0.12, 0.11, 10]} />
        <meshStandardMaterial
          color={isConflict ? '#ef4444' : isMoved ? '#10b981' : '#f59e0b'}
          emissive={isConflict ? '#dc2626' : isMoved ? '#059669' : '#d97706'}
          emissiveIntensity={isConflict || isMoved ? 1.2 : 0.45}
          roughness={0.5}
          transparent={opacity < 1}
          opacity={opacity}
          toneMapped={false}
        />
      </mesh>

      {/* Clean floating table badge */}
      {showLabel && (
        <Html position={[0, 1.48, 0]} center distanceFactor={20} zIndexRange={[5, 0]}>
          <div
            onClick={(e) => {
              e.stopPropagation();
              onSelect();
            }}
            style={{ opacity: Math.max(0.42, opacity) }}
            className={`cursor-pointer px-1.5 py-0.5 rounded text-[9px] font-semibold tracking-wide whitespace-nowrap border transition-all backdrop-blur-sm ${
              isConflict
                ? 'bg-red-500/30 border-red-400 text-red-100 animate-pulse'
                : isMoved
                  ? 'bg-emerald-500/25 border-emerald-400 text-emerald-100'
                  : isSelected
                    ? 'bg-amber-500/30 border-amber-300 text-amber-100'
                    : 'bg-slate-900/70 border-slate-600/60 text-slate-200'
            }`}
          >
            {table.id} {table.wheelchair_ok ? '♿' : ''}{' '}
            <span className="text-slate-400">
              {occupancy}/{table.capacity}
            </span>
          </div>
        </Html>
      )}
    </group>
  );
}

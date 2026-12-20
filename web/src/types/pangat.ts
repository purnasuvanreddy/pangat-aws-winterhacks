export type VenueZone = 'pavilion' | 'patio_heated' | 'lawn_draft';

export type GuestTier = 'senior' | 'wheelchair' | 'family' | 'rsvp_new';

export type CameraPreset = 'aerial' | 'pavilion' | 'heater2' | 'orbit';

export interface VenueTable {
  id: string;
  label: string;
  zone: VenueZone;
  base_warmth: number;
  heater_id: string | null;
  heater_on: boolean;
  capacity: number;
  wheelchair_ok: boolean;
  x: number;
  z: number;
}

export interface Guest {
  id: string;
  name: string;
  group_id: string;
  group_name: string;
  tier: GuestTier;
  age: number;
  wheelchair: boolean;
  warmth_need: number; // 0.0 - 1.0
  is_new_rsvp?: boolean;
  note?: string;
}

export interface RivalConstraint {
  id: string;
  type: 'separate';
  guest_a: string;
  guest_b: string;
  label: string;
}

export interface PlanMetrics {
  hard_conflicts: number;
  capacity_violations: number;
  wheelchair_violations: number;
  rival_violations: number;
  warmth_score: number;
  group_cohesion: number;
  seated_guests: number;
  total_guests: number;
  solve_ms: number;
}

export interface VenuePlan {
  id: 'demo' | 'demo400' | string;
  version: number;
  title: string;
  subtitle: string;
  venue: string;
  temp_c: number;
  tables: VenueTable[];
  guests: Guest[];
  constraints: RivalConstraint[];
  assignments: Record<string, string>; // guest_id -> table_id
  metrics: PlanMetrics;
  updated_at: string;
}

export interface MovedGuest {
  guest_id: string;
  name: string;
  from_table: string;
  to_table: string;
  reason: string;
  tier?: GuestTier;
}

export interface WorkerCandidate {
  worker_id: string;
  label: string;
  seed: number;
  w_churn: number;
  alpha_w: number;
  alpha_g: number;
  hard_conflicts: number;
  warmth_score: number;
  churn: number;
  cost: number;
  is_naive: boolean;
  is_winner: boolean;
  status: 'QUEUED' | 'RUNNING' | 'DONE';
}

export interface RunResult {
  run_id: string;
  mode: 'initial' | 'delta';
  status: 'RUNNING' | 'DONE' | 'FAILED';
  execution_arn?: string;
  winner_worker: string;
  delta_churn: number;
  naive_churn: number;
  solve_ms: number;
  warmth_before: number;
  warmth_after: number;
  candidates: WorkerCandidate[];
  moved_guests: MovedGuest[];
  naive_moved_guests: MovedGuest[];
}

export interface ExportResponse {
  url: string;
  expires_in: number;
  format: 'html' | 'csv';
}

export interface ConflictState {
  open: boolean;
  expectedVersion: number;
  actualVersion: number;
  message: string;
}

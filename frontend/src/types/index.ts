export type UserRole = 'PRIMARY_OWNER' | 'SECONDARY_OWNER' | 'RESTRICTED_DRIVER';

export interface User {
  id: string;
  username: string;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  driver_id?: string | null;
  created_at: string;
}

export interface Driver {
  id: string;
  name: string;
  license_number?: string | null;
  notes?: string | null;
  is_active: boolean;
  consent_given: boolean;
  enrolled_at: string;
  updated_at: string;
  sample_count: number;
}

export type ApprovalStatus = 'PENDING' | 'APPROVED' | 'REJECTED' | 'EXPIRED';

export interface ApprovalRequest {
  id: string;
  event_id?: string | null;
  snapshot_path: string;
  face_confidence: number;
  location_status: string;
  status: ApprovalStatus;
  created_at: string;
  reviewed_at?: string | null;
  reviewed_by_id?: string | null;
  reviewed_by_username?: string | null;
  notes?: string | null;
}

export type AlertSeverity = 'INFO' | 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';

export interface SecurityAlert {
  id: string;
  timestamp: string;
  severity: AlertSeverity;
  alert_type: string;
  title: string;
  description: string;
  is_read: boolean;
  read_at?: string | null;
  event_id?: string | null;
  approval_id?: string | null;
}

export type TrustStatus = 'PENDING' | 'ACCEPTED' | 'DISMISSED';

export interface TrustRecommendation {
  id: string;
  unknown_driver_fingerprint: string;
  driver_name_suggestion: string;
  approval_count: number;
  explanation: string;
  status: TrustStatus;
  sample_snapshot_path?: string | null;
  created_at: string;
  reviewed_at?: string | null;
  decision_notes?: string | null;
}

export interface AuditLog {
  id: string;
  timestamp: string;
  event_type: string;
  actor_id?: string | null;
  actor_username?: string | null;
  actor_role?: string | null;
  resource_type?: string | null;
  resource_id?: string | null;
  status: 'SUCCESS' | 'FAILED' | 'DENIED';
  details?: string | null;
  ip_address?: string | null;
}

export interface CameraTelemetry {
  state: 'STOPPED' | 'STARTING' | 'STREAMING' | 'FALLBACK' | 'ERROR';
  source_type: string;
  fps: number;
  frame_count: number;
  motion_detected: boolean;
  motion_percentage: number;
  motion_area: number;
  bounding_boxes: Array<{ x: number; y: number; width: number; height: number }>;
  active_driver?: string | null;
  verification_status: string;
  timestamp: number;
  drowsiness_detected?: boolean;
  eye_openness?: number;
  distraction_detected?: boolean;
  head_direction?: string;
  head_yaw?: number;
  head_pitch?: number;
  monitoring_status?: string;
}

export interface SystemSummary {
  environment: string;
  version: string;
  total_users: number;
  total_drivers: number;
  pending_approvals: number;
  unread_alerts: number;
  camera_state: string;
  camera_source: string;
  motion_detected: boolean;
}

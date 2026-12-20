export type UserRole = 'admin' | 'engineer' | 'viewer';

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  job_title?: string | null;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface NotificationPreference {
  id: string;
  user_id: string;
  email_enabled: boolean;
  slack_enabled: boolean;
  critical_only: boolean;
  digest_frequency: 'realtime' | 'hourly' | 'daily';
}

export interface Service {
  id: string;
  name: string;
  slug: string;
  service_type: string;
  description?: string | null;
  base_url?: string | null;
  health_status: 'healthy' | 'degraded' | 'down' | string;
  is_monitored: boolean;
  owner_team?: string | null;
  latency_threshold_ms: number;
  error_rate_threshold_pct: number;
  cpu_threshold_pct: number;
  memory_threshold_pct: number;
  created_at: string;
  updated_at: string;
}

export interface ServiceDependency {
  id: string;
  source_service_id: string;
  target_service_id: string;
  dependency_type: string;
  criticality: string;
}

export interface Metric {
  id: string;
  service_id: string;
  recorded_at: string;
  request_count: number;
  success_rate: number;
  error_4xx_count: number;
  error_5xx_count: number;
  error_rate_pct: number;
  avg_response_time_ms: number;
  p50_latency_ms: number;
  p95_latency_ms: number;
  p99_latency_ms: number;
  cpu_usage_pct: number;
  memory_usage_pct: number;
  db_response_time_ms: number;
  availability_pct: number;
}

export interface LogEntry {
  id: string;
  service_id: string;
  logged_at: string;
  level: string;
  message: string;
  trace_id?: string | null;
  endpoint?: string | null;
  status_code?: number | null;
  latency_ms?: number | null;
}

export interface MetricsSummary {
  total_services: number;
  healthy_services: number;
  degraded_services: number;
  down_services: number;
  total_requests: number;
  avg_error_rate_pct: number;
  avg_p95_latency_ms: number;
  avg_cpu_usage_pct: number;
  avg_memory_usage_pct: number;
}

export interface AnomalyRecord {
  id: string;
  service_id: string;
  detector_type: string;
  metric_name: string;
  observed_value: number;
  expected_value?: number | null;
  anomaly_score: number;
  severity: string;
  is_anomaly: boolean;
  evidence?: Record<string, unknown> | null;
  detected_at: string;
}

export interface IncidentEvent {
  id: string;
  incident_id: string;
  actor_id?: string | null;
  event_type: string;
  summary: string;
  created_at: string;
}

export interface IncidentComment {
  id: string;
  incident_id: string;
  author_id?: string | null;
  author_name?: string | null;
  body: string;
  is_internal: boolean;
  created_at: string;
}

export interface Incident {
  id: string;
  title: string;
  description: string;
  status: string;
  severity: string;
  source_service_id?: string | null;
  affected_service_ids: string[];
  probable_root_cause?: string | null;
  root_cause_confidence?: number | null;
  started_at: string;
  acknowledged_at?: string | null;
  resolved_at?: string | null;
  closed_at?: string | null;
  resolution_notes?: string | null;
  time_to_acknowledge_seconds?: number | null;
  time_to_resolve_seconds?: number | null;
  assigned_to_id?: string | null;
  created_at: string;
  updated_at: string;
}

export interface IncidentDetail extends Incident {
  events: IncidentEvent[];
  comments: IncidentComment[];
  source_service_name?: string | null;
  assignee_name?: string | null;
}

export interface RootCauseCandidate {
  service_id: string;
  service_name: string;
  service_slug: string;
  confidence_score: number;
  role?: 'probable_root_cause' | 'propagated_failure' | 'secondary_candidate' | string;
  score_breakdown?: Record<string, number>;
  hypothesis: string;
  supporting_observations: string[];
  affected_dependents?: string[];
  failing_dependencies?: string[];
  alert_count: number;
  error_log_count: number;
}

export interface DownstreamAffectedService {
  service_id: string;
  service_name: string;
  service_slug: string;
  confidence_score: number;
  failing_dependencies: string[];
  reason: string;
}

export interface RootCauseAnalysis {
  incident_id: string;
  first_detected_at: string;
  most_likely_root_cause?: RootCauseCandidate | null;
  downstream_affected_services?: DownstreamAffectedService[];
  candidates: RootCauseCandidate[];
  related_logs: Array<{
    id: string;
    service_id: string;
    level: string;
    message: string;
    endpoint?: string | null;
    status_code?: number | null;
    logged_at: string;
  }>;
  suggested_investigation_steps: string[];
}

export interface Simulation {
  id: string;
  scenario: string;
  target_service_id?: string | null;
  status: string;
  intensity: number;
  duration_seconds: number;
  started_at: string;
  ended_at?: string | null;
  parameters?: Record<string, unknown> | null;
}

export interface AssistantResponse {
  answer: string;
  mode: string;
  observed_facts: string[];
  suggested_steps: string[];
  references: Array<{ type: string; id: string; label: string }>;
}

export interface ReportsSummary {
  total_incidents: number;
  active_incidents: number;
  resolved_incidents: number;
  critical_incidents: number;
  avg_time_to_acknowledge_seconds: number;
  avg_time_to_resolve_seconds: number;
  by_severity: Record<string, number>;
  by_status: Record<string, number>;
  availability_by_service: Array<{
    service_id: string;
    service_name: string;
    health_status: string;
    availability_pct: number;
  }>;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

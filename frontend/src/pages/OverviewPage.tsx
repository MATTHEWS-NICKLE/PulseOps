import { useMemo } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  AlertOctagon,
  Cpu,
  Gauge,
  Play,
  Server,
  ShieldAlert,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { apiRequest } from '@/api/client';
import { useAuth } from '@/contexts/AuthContext';
import type {
  Incident,
  Metric,
  MetricsSummary,
  PaginatedResponse,
  Service,
} from '@/types/api';
import {
  Button,
  Card,
  CardHeader,
  EmptyState,
  ErrorBanner,
  HealthBadge,
  IncidentStatusBadge,
  LoadingState,
  SeverityBadge,
} from '@/components/ui/Primitives';

export function OverviewPage() {
  const { canMutate } = useAuth();
  const queryClient = useQueryClient();

  const summaryQ = useQuery({
    queryKey: ['metrics-summary'],
    queryFn: () => apiRequest<MetricsSummary>('/metrics/summary'),
    refetchInterval: 15000,
  });

  const servicesQ = useQuery({
    queryKey: ['services'],
    queryFn: () => apiRequest<Service[]>('/services'),
    refetchInterval: 15000,
  });

  const metricsQ = useQuery({
    queryKey: ['metrics', 'overview'],
    queryFn: () => apiRequest<Metric[]>('/metrics?hours=6&limit=120'),
    refetchInterval: 15000,
  });

  const incidentsQ = useQuery({
    queryKey: ['incidents', 'recent'],
    queryFn: () => apiRequest<PaginatedResponse<Incident>>('/incidents?page=1&page_size=6'),
    refetchInterval: 15000,
  });

  const detectMutation = useMutation({
    mutationFn: () => apiRequest('/detection/run', { method: 'POST' }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['incidents'] });
      void queryClient.invalidateQueries({ queryKey: ['anomalies'] });
      void queryClient.invalidateQueries({ queryKey: ['services'] });
    },
  });

  const chartData = useMemo(() => {
    if (!metricsQ.data) return [];
    const buckets = new Map<string, { time: string; p95: number[]; err: number[] }>();
    for (const m of metricsQ.data) {
      const d = new Date(m.recorded_at);
      const key = `${d.getHours().toString().padStart(2, '0')}:${d
        .getMinutes()
        .toString()
        .padStart(2, '0')}`;
      const b = buckets.get(key) || { time: key, p95: [], err: [] };
      b.p95.push(m.p95_latency_ms);
      b.err.push(m.error_rate_pct);
      buckets.set(key, b);
    }
    return Array.from(buckets.values()).map((b) => ({
      time: b.time,
      p95_latency_ms: Math.round(b.p95.reduce((a, c) => a + c, 0) / b.p95.length),
      error_rate_pct: Number(
        (b.err.reduce((a, c) => a + c, 0) / b.err.length).toFixed(2)
      ),
    }));
  }, [metricsQ.data]);

  if (summaryQ.isLoading || servicesQ.isLoading) {
    return <LoadingState message="Loading platform overview..." />;
  }

  if (summaryQ.error) {
    return <ErrorBanner message={(summaryQ.error as Error).message} />;
  }

  const summary = summaryQ.data!;
  const incidents = incidentsQ.data?.items || [];
  const activeIncidents = incidents.filter(
    (i) => !['resolved', 'closed'].includes(i.status)
  ).length;
  const criticalIncidents = incidents.filter(
    (i) => i.severity === 'critical' && !['resolved', 'closed'].includes(i.status)
  ).length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-white">Operations Overview</h1>
          <p className="text-xs text-slate-400">
            Real-time service health, telemetry aggregation, and active incident posture
          </p>
        </div>
        {canMutate && (
          <Button
            onClick={() => detectMutation.mutate()}
            disabled={detectMutation.isPending}
            size="sm"
          >
            <Play className="h-3.5 w-3.5" />
            {detectMutation.isPending ? 'Running Detection...' : 'Run Detection & Correlation'}
          </Button>
        )}
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Card className="p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-400">Monitored Services</span>
            <Server className="h-4 w-4 text-blue-400" />
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="text-2xl font-bold text-white">{summary.total_services}</span>
            <span className="text-xs text-emerald-400">{summary.healthy_services} healthy</span>
            {summary.degraded_services > 0 && (
              <span className="text-xs text-amber-400">{summary.degraded_services} degraded</span>
            )}
            {summary.down_services > 0 && (
              <span className="text-xs text-rose-400">{summary.down_services} down</span>
            )}
          </div>
        </Card>

        <Card className="p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-400">Active Incidents</span>
            <AlertOctagon className="h-4 w-4 text-rose-400" />
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="text-2xl font-bold text-white">{activeIncidents}</span>
            <span className="text-xs text-rose-400">{criticalIncidents} critical</span>
          </div>
        </Card>

        <Card className="p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-400">Avg P95 Latency / Error</span>
            <Gauge className="h-4 w-4 text-violet-400" />
          </div>
          <div className="mt-2 flex items-baseline gap-3">
            <span className="text-2xl font-bold text-white">
              {summary.avg_p95_latency_ms}ms
            </span>
            <span className="text-xs text-slate-300">
              {summary.avg_error_rate_pct}% err ({summary.total_requests} req)
            </span>
          </div>
        </Card>

        <Card className="p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-400">Cluster Resource Avg</span>
            <Cpu className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="mt-2 flex items-baseline gap-3">
            <span className="text-2xl font-bold text-white">{summary.avg_cpu_usage_pct}%</span>
            <span className="text-xs text-slate-300">
              CPU &middot; {summary.avg_memory_usage_pct}% Mem
            </span>
          </div>
        </Card>
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader
            title="Cluster P95 Response Time (ms)"
            subtitle="Aggregated across monitored services"
          />
          <div className="h-64 p-4">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData}>
                <defs>
                  <linearGradient id="p95Grad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#3b82f6" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="time" stroke="#64748b" fontSize={11} />
                <YAxis stroke="#64748b" fontSize={11} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#0f172a',
                    borderColor: '#334155',
                    fontSize: '12px',
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="p95_latency_ms"
                  stroke="#3b82f6"
                  fillOpacity={1}
                  fill="url(#p95Grad)"
                  name="P95 Latency (ms)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <CardHeader
            title="Cluster Error Rate (%)"
            subtitle="HTTP 4xx & 5xx error percentage"
          />
          <div className="h-64 p-4">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData}>
                <defs>
                  <linearGradient id="errGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#f43f5e" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#f43f5e" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="time" stroke="#64748b" fontSize={11} />
                <YAxis stroke="#64748b" fontSize={11} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#0f172a',
                    borderColor: '#334155',
                    fontSize: '12px',
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="error_rate_pct"
                  stroke="#f43f5e"
                  fillOpacity={1}
                  fill="url(#errGrad)"
                  name="Error Rate (%)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {/* Services & Recent Incidents */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader
            title="Service Health Status"
            action={
              <Link to="/services" className="text-xs text-blue-400 hover:underline">
                View all
              </Link>
            }
          />
          <div className="divide-y divide-slate-800/80">
            {(servicesQ.data || []).map((svc) => (
              <Link
                key={svc.id}
                to={`/services?selected=${svc.id}`}
                className="flex items-center justify-between px-5 py-3 hover:bg-slate-800/40 transition-colors"
              >
                <div>
                  <p className="text-sm font-medium text-slate-100">{svc.name}</p>
                  <p className="text-xs text-slate-400">
                    {svc.service_type} &middot; {svc.owner_team || 'Platform'}
                  </p>
                </div>
                <HealthBadge status={svc.health_status} />
              </Link>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader
            title="Recent Incidents"
            action={
              <Link to="/incidents" className="text-xs text-blue-400 hover:underline">
                Incident Center
              </Link>
            }
          />
          {incidents.length === 0 ? (
            <EmptyState
              title="No active or historical incidents"
              description="System is operating normally. Trigger a scenario in Simulation Lab to test automated correlation."
            />
          ) : (
            <div className="divide-y divide-slate-800/80">
              {incidents.map((inc) => (
                <Link
                  key={inc.id}
                  to={`/incidents/${inc.id}`}
                  className="flex items-center justify-between gap-3 px-5 py-3 hover:bg-slate-800/40 transition-colors"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-slate-100">{inc.title}</p>
                    <p className="text-xs text-slate-400">
                      Started {new Date(inc.started_at).toLocaleString()}
                    </p>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <SeverityBadge severity={inc.severity} />
                    <IncidentStatusBadge status={inc.status} />
                  </div>
                </Link>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}

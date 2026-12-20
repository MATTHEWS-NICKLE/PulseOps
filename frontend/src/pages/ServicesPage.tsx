import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { apiRequest } from '@/api/client';
import type { LogEntry, Metric, Service, ServiceDependency } from '@/types/api';
import {
  Card,
  CardHeader,
  EmptyState,
  HealthBadge,
  LoadingState,
} from '@/components/ui/Primitives';

export function ServicesPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [selectedId, setSelectedId] = useState<string | null>(searchParams.get('selected'));

  const servicesQ = useQuery({
    queryKey: ['services'],
    queryFn: () => apiRequest<Service[]>('/services'),
    refetchInterval: 15000,
  });

  useEffect(() => {
    if (!selectedId && servicesQ.data?.length) {
      setSelectedId(servicesQ.data[0].id);
    }
  }, [servicesQ.data, selectedId]);

  const activeService = servicesQ.data?.find((s) => s.id === selectedId) || null;

  const metricsQ = useQuery({
    queryKey: ['service-metrics', selectedId],
    queryFn: () => apiRequest<Metric[]>(`/services/${selectedId}/metrics?hours=6&limit=60`),
    enabled: Boolean(selectedId),
    refetchInterval: 15000,
  });

  const logsQ = useQuery({
    queryKey: ['service-logs', selectedId],
    queryFn: () => apiRequest<LogEntry[]>(`/services/${selectedId}/logs?limit=25`),
    enabled: Boolean(selectedId),
    refetchInterval: 15000,
  });

  const depsQ = useQuery({
    queryKey: ['service-deps', selectedId],
    queryFn: () => apiRequest<ServiceDependency[]>(`/services/${selectedId}/dependencies`),
    enabled: Boolean(selectedId),
  });

  if (servicesQ.isLoading) return <LoadingState message="Loading services..." />;

  const servicesById = new Map((servicesQ.data || []).map((s) => [s.id, s]));
  const chartData = (metricsQ.data || []).map((m) => ({
    time: new Date(m.recorded_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    p50: m.p50_latency_ms,
    p95: m.p95_latency_ms,
    p99: m.p99_latency_ms,
    error_rate: m.error_rate_pct,
    cpu: m.cpu_usage_pct,
    memory: m.memory_usage_pct,
  }));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-white">Service Monitoring</h1>
        <p className="text-xs text-slate-400">
          Inspect live latency percentiles, error rates, resource usage, dependencies, and logs
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-4">
        {/* Service List */}
        <Card className="lg:col-span-1">
          <CardHeader title="Monitored Services" />
          <div className="divide-y divide-slate-800/80">
            {(servicesQ.data || []).map((svc) => (
              <button
                key={svc.id}
                onClick={() => {
                  setSelectedId(svc.id);
                  setSearchParams({ selected: svc.id });
                }}
                className={`w-full text-left px-4 py-3 transition-colors cursor-pointer ${
                  svc.id === selectedId ? 'bg-blue-600/15 border-l-2 border-blue-500' : 'hover:bg-slate-800/40'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-medium text-slate-100">{svc.name}</span>
                  <HealthBadge status={svc.health_status} />
                </div>
                <p className="text-xs text-slate-400 mt-1">{svc.slug}</p>
              </button>
            ))}
          </div>
        </Card>

        {/* Service Detail */}
        <div className="lg:col-span-3 space-y-4">
          {activeService ? (
            <>
              <Card className="p-5">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-3">
                      <h2 className="text-lg font-bold text-white">{activeService.name}</h2>
                      <HealthBadge status={activeService.health_status} />
                    </div>
                    <p className="text-xs text-slate-400 mt-1">{activeService.description}</p>
                  </div>
                  <div className="text-right text-xs text-slate-400">
                    <p>Latency SLA: &le; {activeService.latency_threshold_ms}ms</p>
                    <p>Error SLA: &le; {activeService.error_rate_threshold_pct}%</p>
                  </div>
                </div>
              </Card>

              <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                <Card>
                  <CardHeader title="Latency Percentiles (ms)" subtitle="P50 / P95 / P99" />
                  <div className="h-56 p-4">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={chartData}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                        <XAxis dataKey="time" stroke="#64748b" fontSize={11} />
                        <YAxis stroke="#64748b" fontSize={11} />
                        <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: '12px' }} />
                        <Line type="monotone" dataKey="p50" stroke="#10b981" dot={false} name="P50" />
                        <Line type="monotone" dataKey="p95" stroke="#3b82f6" dot={false} name="P95" />
                        <Line type="monotone" dataKey="p99" stroke="#8b5cf6" dot={false} name="P99" />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </Card>

                <Card>
                  <CardHeader title="Error Rate &amp; Resource Usage (%)" />
                  <div className="h-56 p-4">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={chartData}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                        <XAxis dataKey="time" stroke="#64748b" fontSize={11} />
                        <YAxis stroke="#64748b" fontSize={11} />
                        <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: '12px' }} />
                        <Line type="monotone" dataKey="error_rate" stroke="#f43f5e" dot={false} name="Error %" />
                        <Line type="monotone" dataKey="cpu" stroke="#f59e0b" dot={false} name="CPU %" />
                        <Line type="monotone" dataKey="memory" stroke="#06b6d4" dot={false} name="Mem %" />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </Card>
              </div>

              <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                <Card>
                  <CardHeader title="Dependencies" />
                  <div className="p-4 space-y-2 text-xs">
                    {(depsQ.data || []).length === 0 ? (
                      <p className="text-slate-400">No dependency edges configured.</p>
                    ) : (
                      (depsQ.data || []).map((d) => {
                        const src = servicesById.get(d.source_service_id)?.name || d.source_service_id;
                        const tgt = servicesById.get(d.target_service_id)?.name || d.target_service_id;
                        return (
                          <div
                            key={d.id}
                            className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2"
                          >
                            <span className="text-slate-200">
                              {src} &rarr; {tgt}
                            </span>
                            <span className="uppercase text-[10px] text-slate-400">
                              {d.dependency_type} ({d.criticality})
                            </span>
                          </div>
                        );
                      })
                    )}
                  </div>
                </Card>

                <Card>
                  <CardHeader title="Recent Service Logs" />
                  <div className="max-h-56 overflow-y-auto divide-y divide-slate-800/80">
                    {(logsQ.data || []).length === 0 ? (
                      <p className="p-4 text-xs text-slate-400">No logs recorded yet.</p>
                    ) : (
                      (logsQ.data || []).map((lg) => (
                        <div key={lg.id} className="px-4 py-2 text-xs">
                          <div className="flex items-center justify-between">
                            <span
                              className={
                                lg.level === 'ERROR'
                                  ? 'font-semibold text-rose-400'
                                  : lg.level === 'WARN'
                                  ? 'font-semibold text-amber-400'
                                  : 'font-semibold text-blue-400'
                              }
                            >
                              [{lg.level}]
                            </span>
                            <span className="text-slate-500">
                              {new Date(lg.logged_at).toLocaleTimeString()}
                            </span>
                          </div>
                          <p className="text-slate-300 mt-0.5">{lg.message}</p>
                        </div>
                      ))
                    )}
                  </div>
                </Card>
              </div>
            </>
          ) : (
            <EmptyState title="Select a service" description="Choose a service from the left panel." />
          )}
        </div>
      </div>
    </div>
  );
}

import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { Download } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { apiRequest, downloadCsvReport } from '@/api/client';
import type { Incident, ReportsSummary } from '@/types/api';
import {
  Button,
  Card,
  CardHeader,
  HealthBadge,
  IncidentStatusBadge,
  LoadingState,
  SeverityBadge,
} from '@/components/ui/Primitives';

export function ReportsPage() {
  const summaryQ = useQuery({
    queryKey: ['reports-summary'],
    queryFn: () => apiRequest<ReportsSummary>('/reports/summary'),
  });

  const historyQ = useQuery({
    queryKey: ['reports-incidents'],
    queryFn: () => apiRequest<Incident[]>('/reports/incidents'),
  });

  if (summaryQ.isLoading) return <LoadingState message="Generating incident reports..." />;

  const s = summaryQ.data!;
  const severityChart = Object.entries(s.by_severity).map(([name, count]) => ({
    name: name.toUpperCase(),
    count,
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-white">Reports &amp; SLA Analytics</h1>
          <p className="text-xs text-slate-400">
            Incident frequency, mean time to acknowledge/resolve, and service availability
          </p>
        </div>
        <Button size="sm" variant="secondary" onClick={() => void downloadCsvReport()}>
          <Download className="h-4 w-4" />
          Export CSV
        </Button>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Card className="p-4">
          <p className="text-xs text-slate-400">Total Incidents</p>
          <p className="mt-1 text-2xl font-bold text-white">{s.total_incidents}</p>
        </Card>
        <Card className="p-4">
          <p className="text-xs text-slate-400">Resolved / Closed</p>
          <p className="mt-1 text-2xl font-bold text-emerald-400">{s.resolved_incidents}</p>
        </Card>
        <Card className="p-4">
          <p className="text-xs text-slate-400">Avg Time to Acknowledge</p>
          <p className="mt-1 text-2xl font-bold text-white">{s.avg_time_to_acknowledge_seconds}s</p>
        </Card>
        <Card className="p-4">
          <p className="text-xs text-slate-400">Avg Time to Resolve</p>
          <p className="mt-1 text-2xl font-bold text-white">{s.avg_time_to_resolve_seconds}s</p>
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader title="Incidents by Severity" />
          <div className="h-60 p-4">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={severityChart}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="name" stroke="#64748b" fontSize={11} />
                <YAxis stroke="#64748b" fontSize={11} allowDecimals={false} />
                <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: '12px' }} />
                <Bar dataKey="count" fill="#3b82f6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <CardHeader title="Service Availability" />
          <div className="divide-y divide-slate-800/80">
            {s.availability_by_service.map((svc) => (
              <div key={svc.service_id} className="flex items-center justify-between px-5 py-3 text-xs">
                <span className="font-medium text-slate-100">{svc.service_name}</span>
                <div className="flex items-center gap-3">
                  <span className="font-mono text-slate-300">{svc.availability_pct}%</span>
                  <HealthBadge status={svc.health_status} />
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>

      <Card>
        <CardHeader title="Historical Incident Log" />
        <div className="divide-y divide-slate-800/80">
          {(historyQ.data || []).map((inc) => (
            <Link
              key={inc.id}
              to={`/incidents/${inc.id}`}
              className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 text-xs hover:bg-slate-800/40"
            >
              <div>
                <p className="font-medium text-slate-100">{inc.title}</p>
                <p className="text-slate-400">
                  Started {new Date(inc.started_at).toLocaleString()}
                  {inc.time_to_resolve_seconds !== null && inc.time_to_resolve_seconds !== undefined
                    ? ` • TTR ${inc.time_to_resolve_seconds}s`
                    : ''}
                </p>
              </div>
              <div className="flex items-center gap-2">
                <SeverityBadge severity={inc.severity} />
                <IncidentStatusBadge status={inc.status} />
              </div>
            </Link>
          ))}
        </div>
      </Card>
    </div>
  );
}

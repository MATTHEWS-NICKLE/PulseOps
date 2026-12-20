import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, Search } from 'lucide-react';
import { apiRequest } from '@/api/client';
import { useAuth } from '@/contexts/AuthContext';
import type { Incident, PaginatedResponse, Service } from '@/types/api';
import {
  Button,
  Card,
  CardHeader,
  EmptyState,
  IncidentStatusBadge,
  LoadingState,
  SeverityBadge,
} from '@/components/ui/Primitives';

export function IncidentsPage() {
  const { canMutate } = useAuth();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [severityFilter, setSeverityFilter] = useState('');
  const [showCreate, setShowCreate] = useState(false);

  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [severity, setSeverity] = useState<'critical' | 'high' | 'medium' | 'low'>('high');
  const [serviceId, setServiceId] = useState('');

  const incidentsQ = useQuery({
    queryKey: ['incidents', search, statusFilter, severityFilter],
    queryFn: () => {
      const params = new URLSearchParams({ page: '1', page_size: '50' });
      if (search) params.set('search', search);
      if (statusFilter) params.set('status', statusFilter);
      if (severityFilter) params.set('severity', severityFilter);
      return apiRequest<PaginatedResponse<Incident>>(`/incidents?${params.toString()}`);
    },
    refetchInterval: 15000,
  });

  const servicesQ = useQuery({
    queryKey: ['services'],
    queryFn: () => apiRequest<Service[]>('/services'),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiRequest<Incident>('/incidents', {
        method: 'POST',
        body: JSON.stringify({
          title,
          description,
          severity,
          source_service_id: serviceId || null,
          affected_service_ids: serviceId ? [serviceId] : [],
        }),
      }),
    onSuccess: () => {
      setShowCreate(false);
      setTitle('');
      setDescription('');
      void queryClient.invalidateQueries({ queryKey: ['incidents'] });
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-white">Incident Center</h1>
          <p className="text-xs text-slate-400">
            Track correlated incidents, assignments, SLAs, and resolution timelines
          </p>
        </div>
        {canMutate && (
          <Button onClick={() => setShowCreate((v) => !v)} size="sm">
            <Plus className="h-4 w-4" />
            Declare Incident
          </Button>
        )}
      </div>

      {showCreate && canMutate && (
        <Card className="p-5">
          <h3 className="text-sm font-semibold text-white mb-3">Declare New Incident</h3>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Incident title"
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
            />
            <div className="flex gap-2">
              <select
                value={severity}
                onChange={(e) => setSeverity(e.target.value as typeof severity)}
                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 flex-1"
              >
                <option value="critical">Critical</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
              <select
                value={serviceId}
                onChange={(e) => setServiceId(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 flex-1"
              >
                <option value="">Select service (optional)</option>
                {(servicesQ.data || []).map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <textarea
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Describe observed impact and symptoms..."
            rows={3}
            className="mt-3 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
          />
          <div className="mt-3 flex justify-end gap-2">
            <Button variant="secondary" size="sm" onClick={() => setShowCreate(false)}>
              Cancel
            </Button>
            <Button
              size="sm"
              disabled={!title.trim() || !description.trim() || createMutation.isPending}
              onClick={() => createMutation.mutate()}
            >
              {createMutation.isPending ? 'Creating...' : 'Create Incident'}
            </Button>
          </div>
        </Card>
      )}

      {/* Filters */}
      <Card className="p-4">
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search incidents..."
              className="w-full rounded-lg border border-slate-700 bg-slate-950 pl-9 pr-3 py-1.5 text-sm text-slate-100"
            />
          </div>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-slate-100"
          >
            <option value="">All Statuses</option>
            <option value="open">Open</option>
            <option value="investigating">Investigating</option>
            <option value="identified">Identified</option>
            <option value="monitoring">Monitoring</option>
            <option value="resolved">Resolved</option>
            <option value="closed">Closed</option>
          </select>
          <select
            value={severityFilter}
            onChange={(e) => setSeverityFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-slate-100"
          >
            <option value="">All Severities</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>
        </div>
      </Card>

      <Card>
        <CardHeader title={`Incidents (${incidentsQ.data?.total ?? 0})`} />
        {incidentsQ.isLoading ? (
          <LoadingState message="Loading incidents..." />
        ) : (incidentsQ.data?.items || []).length === 0 ? (
          <EmptyState
            title="No matching incidents"
            description="Adjust your filters or trigger a failure simulation in Simulation Lab."
          />
        ) : (
          <div className="divide-y divide-slate-800/80">
            {(incidentsQ.data?.items || []).map((inc) => (
              <Link
                key={inc.id}
                to={`/incidents/${inc.id}`}
                className="flex flex-wrap items-center justify-between gap-4 px-5 py-3.5 hover:bg-slate-800/40 transition-colors"
              >
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-semibold text-slate-100">{inc.title}</p>
                  <p className="text-xs text-slate-400 truncate mt-0.5">{inc.description}</p>
                  <p className="text-[11px] text-slate-500 mt-1">
                    Started {new Date(inc.started_at).toLocaleString()}
                    {inc.probable_root_cause ? ` • ${inc.probable_root_cause}` : ''}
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
  );
}

import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Background,
  Controls,
  MarkerType,
  ReactFlow,
  type Edge,
  type Node,
} from '@xyflow/react';
import { apiRequest } from '@/api/client';
import type {
  Incident,
  Metric,
  PaginatedResponse,
  Service,
  ServiceDependency,
} from '@/types/api';
import { Card, CardHeader, HealthBadge, LoadingState } from '@/components/ui/Primitives';

const INITIAL_POSITIONS: Record<string, { x: number; y: number }> = {
  'user-service': { x: 80, y: 150 },
  'order-service': { x: 340, y: 150 },
  'payment-service': { x: 600, y: 60 },
  'inventory-service': { x: 600, y: 240 },
  postgresql: { x: 860, y: 150 },
};

export function DependencyMapPage() {
  const [selectedServiceId, setSelectedServiceId] = useState<string | null>(null);

  const servicesQ = useQuery({
    queryKey: ['services'],
    queryFn: () => apiRequest<Service[]>('/services'),
    refetchInterval: 15000,
  });

  const depsQ = useQuery({
    queryKey: ['dependencies'],
    queryFn: () => apiRequest<ServiceDependency[]>('/dependencies'),
  });

  const incidentsQ = useQuery({
    queryKey: ['incidents', 'active-map'],
    queryFn: () => apiRequest<PaginatedResponse<Incident>>('/incidents?page=1&page_size=20'),
    refetchInterval: 15000,
  });

  const selectedMetricsQ = useQuery({
    queryKey: ['service-metrics', selectedServiceId],
    queryFn: () => apiRequest<Metric[]>(`/services/${selectedServiceId}/metrics?hours=2&limit=5`),
    enabled: Boolean(selectedServiceId),
  });

  const activeIncidents = (incidentsQ.data?.items || []).filter(
    (i) => !['resolved', 'closed'].includes(i.status)
  );
  const affectedSet = new Set<string>();
  const sourceSet = new Set<string>();
  for (const inc of activeIncidents) {
    (inc.affected_service_ids || []).forEach((id) => affectedSet.add(id));
    if (inc.source_service_id) sourceSet.add(inc.source_service_id);
  }

  const nodes: Node[] = useMemo(() => {
    return (servicesQ.data || []).map((svc, idx) => {
      const isSource = sourceSet.has(svc.id);
      const isAffected = affectedSet.has(svc.id);
      const borderColor = isSource
        ? '#f43f5e'
        : isAffected || svc.health_status === 'degraded'
        ? '#f59e0b'
        : svc.health_status === 'down'
        ? '#f43f5e'
        : '#10b981';

      return {
        id: svc.id,
        position: INITIAL_POSITIONS[svc.slug] || { x: 100 + idx * 180, y: 120 },
        data: {
          label: (
            <div className="text-left">
              <div className="text-xs font-bold text-white">{svc.name}</div>
              <div className="text-[10px] text-slate-300 capitalize">
                {svc.health_status}
                {isSource ? ' • Suspected Source' : isAffected ? ' • Impacted' : ''}
              </div>
            </div>
          ),
        },
        style: {
          background: '#0f172a',
          border: `2px solid ${borderColor}`,
          borderRadius: '10px',
          padding: '10px 14px',
          minWidth: 165,
          color: '#f8fafc',
        },
      };
    });
  }, [servicesQ.data, activeIncidents]);

  const edges: Edge[] = useMemo(() => {
    return (depsQ.data || []).map((dep) => {
      const isImpactedEdge =
        affectedSet.has(dep.source_service_id) && affectedSet.has(dep.target_service_id);
      return {
        id: dep.id,
        source: dep.source_service_id,
        target: dep.target_service_id,
        label: dep.dependency_type.toUpperCase(),
        animated: isImpactedEdge,
        style: { stroke: isImpactedEdge ? '#f59e0b' : '#475569', strokeWidth: 2 },
        labelStyle: { fill: '#94a3b8', fontSize: 10 },
        markerEnd: {
          type: MarkerType.ArrowClosed,
          color: isImpactedEdge ? '#f59e0b' : '#64748b',
        },
      };
    });
  }, [depsQ.data, activeIncidents]);

  if (servicesQ.isLoading || depsQ.isLoading) {
    return <LoadingState message="Building service dependency topology..." />;
  }

  const selectedService = servicesQ.data?.find((s) => s.id === selectedServiceId) || null;
  const latestMetric = selectedMetricsQ.data?.[selectedMetricsQ.data.length - 1] || null;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-white">Service Dependency Map</h1>
        <p className="text-xs text-slate-400">
          Interactive architecture graph highlighting impacted services and suspected root cause sources
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-4">
        <Card className="lg:col-span-3 h-[480px] overflow-hidden">
          <ReactFlow
            nodes={nodes}
            edges={edges}
            fitView
            onNodeClick={(_, node) => setSelectedServiceId(node.id)}
          >
            <Background color="#1e293b" gap={18} />
            <Controls />
          </ReactFlow>
        </Card>

        <Card className="lg:col-span-1">
          <CardHeader title="Node Inspector" subtitle="Click any service node" />
          <div className="p-4 space-y-3 text-xs">
            {selectedService ? (
              <>
                <div className="flex items-center justify-between">
                  <span className="text-sm font-semibold text-white">{selectedService.name}</span>
                  <HealthBadge status={selectedService.health_status} />
                </div>
                <p className="text-slate-400">{selectedService.description}</p>
                {latestMetric ? (
                  <div className="space-y-2 rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                    <div className="flex justify-between">
                      <span className="text-slate-400">P95 Latency</span>
                      <span className="font-mono text-slate-100">{latestMetric.p95_latency_ms}ms</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-400">Error Rate</span>
                      <span className="font-mono text-slate-100">{latestMetric.error_rate_pct}%</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-400">CPU / Memory</span>
                      <span className="font-mono text-slate-100">
                        {latestMetric.cpu_usage_pct}% / {latestMetric.memory_usage_pct}%
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-400">Availability</span>
                      <span className="font-mono text-slate-100">{latestMetric.availability_pct}%</span>
                    </div>
                  </div>
                ) : (
                  <p className="text-slate-500">No recent metrics available.</p>
                )}
              </>
            ) : (
              <p className="text-slate-400">
                Select a node in the dependency graph to inspect its live health and telemetry.
              </p>
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}

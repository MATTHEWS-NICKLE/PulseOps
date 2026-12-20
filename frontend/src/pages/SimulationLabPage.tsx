import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { FlaskConical, Play, Square } from 'lucide-react';
import { apiRequest } from '@/api/client';
import { useAuth } from '@/contexts/AuthContext';
import type { AnomalyRecord, Service, Simulation } from '@/types/api';
import {
  Button,
  Card,
  CardHeader,
  ErrorBanner,
  HealthBadge,
  LoadingState,
  SeverityBadge,
} from '@/components/ui/Primitives';

const SCENARIOS = [
  {
    id: 'payment_service_failure',
    name: 'Payment Service Failure',
    description: 'Injects HTTP 5xx failures and latency into Payment Service, propagating to Order Service.',
  },
  {
    id: 'database_latency',
    name: 'Database Latency',
    description: 'Adds configurable SQL query latency to PostgreSQL, slowing dependent services.',
  },
  {
    id: 'high_traffic',
    name: 'High Traffic Surge',
    description: 'Simulates elevated ingress request volume and CPU saturation.',
  },
  {
    id: 'network_timeout',
    name: 'Network Timeout',
    description: 'Simulates inter-service RPC timeouts between Order and Payment services.',
  },
  {
    id: 'memory_pressure',
    name: 'Memory Pressure (Bounded)',
    description: 'Allocates a safe bounded test buffer (max 64MB) and emits resource telemetry.',
  },
  {
    id: 'error_rate_spike',
    name: 'Error Rate Spike',
    description: 'Increases controlled 5xx application exceptions on the target service.',
  },
];

export function SimulationLabPage() {
  const { canMutate } = useAuth();
  const queryClient = useQueryClient();

  const [scenario, setScenario] = useState(SCENARIOS[0].id);
  const [targetSlug, setTargetSlug] = useState('');
  const [intensity, setIntensity] = useState(7);
  const [durationSeconds, setDurationSeconds] = useState(120);
  const [error, setError] = useState<string | null>(null);

  const simsQ = useQuery({
    queryKey: ['simulations'],
    queryFn: () => apiRequest<Simulation[]>('/simulations'),
    refetchInterval: 8000,
  });

  const servicesQ = useQuery({
    queryKey: ['services'],
    queryFn: () => apiRequest<Service[]>('/services'),
    refetchInterval: 8000,
  });

  const anomaliesQ = useQuery({
    queryKey: ['anomalies'],
    queryFn: () => apiRequest<AnomalyRecord[]>('/anomalies?limit=8'),
    refetchInterval: 8000,
  });

  const startMutation = useMutation({
    mutationFn: () =>
      apiRequest<Simulation>('/simulations/start', {
        method: 'POST',
        body: JSON.stringify({
          scenario,
          target_service_slug: targetSlug || null,
          intensity,
          duration_seconds: durationSeconds,
        }),
      }),
    onSuccess: () => {
      setError(null);
      void queryClient.invalidateQueries({ queryKey: ['simulations'] });
      void queryClient.invalidateQueries({ queryKey: ['services'] });
      void queryClient.invalidateQueries({ queryKey: ['anomalies'] });
      void queryClient.invalidateQueries({ queryKey: ['incidents'] });
    },
    onError: (err: Error) => setError(err.message),
  });

  const stopMutation = useMutation({
    mutationFn: (simId: string) =>
      apiRequest<Simulation>(`/simulations/${simId}/stop`, { method: 'POST' }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['simulations'] });
      void queryClient.invalidateQueries({ queryKey: ['services'] });
    },
  });

  if (simsQ.isLoading) return <LoadingState message="Loading Simulation Lab..." />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-white">Failure Simulation Lab</h1>
        <p className="text-xs text-slate-400">
          Trigger controlled chaos scenarios to generate real telemetry, anomalies, and correlated incidents
        </p>
      </div>

      {error && <ErrorBanner message={error} />}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2 p-5 space-y-4">
          <div className="flex items-center gap-2">
            <FlaskConical className="h-4 w-4 text-violet-400" />
            <h2 className="text-sm font-semibold text-white">Configure Failure Scenario</h2>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {SCENARIOS.map((sc) => (
              <button
                key={sc.id}
                type="button"
                onClick={() => setScenario(sc.id)}
                className={`rounded-lg border p-3 text-left transition-colors cursor-pointer ${
                  scenario === sc.id
                    ? 'border-blue-500 bg-blue-600/15'
                    : 'border-slate-800 bg-slate-950/60 hover:border-slate-700'
                }`}
              >
                <p className="text-sm font-semibold text-white">{sc.name}</p>
                <p className="text-xs text-slate-400 mt-1">{sc.description}</p>
              </button>
            ))}
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3 pt-2">
            <div>
              <label className="block text-xs text-slate-400 mb-1">Target Service (optional)</label>
              <select
                value={targetSlug}
                onChange={(e) => setTargetSlug(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              >
                <option value="">Scenario Default</option>
                {(servicesQ.data || []).map((s) => (
                  <option key={s.id} value={s.slug}>
                    {s.name}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs text-slate-400 mb-1">
                Intensity: <span className="text-white font-semibold">{intensity}/10</span>
              </label>
              <input
                type="range"
                min={1}
                max={10}
                value={intensity}
                onChange={(e) => setIntensity(Number(e.target.value))}
                className="w-full accent-blue-500 mt-2"
              />
            </div>

            <div>
              <label className="block text-xs text-slate-400 mb-1">Duration</label>
              <select
                value={durationSeconds}
                onChange={(e) => setDurationSeconds(Number(e.target.value))}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              >
                <option value={30}>30 seconds</option>
                <option value={60}>1 minute</option>
                <option value={120}>2 minutes</option>
                <option value={300}>5 minutes</option>
              </select>
            </div>
          </div>

          <div className="flex justify-end pt-2">
            {canMutate ? (
              <Button
                onClick={() => startMutation.mutate()}
                disabled={startMutation.isPending}
              >
                <Play className="h-4 w-4" />
                {startMutation.isPending ? 'Injecting Fault...' : 'Start Simulation'}
              </Button>
            ) : (
              <p className="text-xs text-slate-400">Viewer role cannot trigger simulations.</p>
            )}
          </div>
        </Card>

        {/* Live Telemetry Feedback */}
        <Card>
          <CardHeader title="Live Service Posture" subtitle="Real-time health &amp; recent anomalies" />
          <div className="p-4 space-y-3">
            {(servicesQ.data || []).map((svc) => (
              <div key={svc.id} className="flex items-center justify-between text-xs">
                <span className="text-slate-200 font-medium">{svc.name}</span>
                <HealthBadge status={svc.health_status} />
              </div>
            ))}

            <div className="border-t border-slate-800 pt-3">
              <p className="text-xs font-semibold text-slate-300 mb-2">Latest Anomalies</p>
              <div className="space-y-2 max-h-48 overflow-y-auto">
                {(anomaliesQ.data || []).map((an) => (
                  <div
                    key={an.id}
                    className="rounded-md border border-slate-800 bg-slate-950/60 p-2 text-[11px]"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-mono text-slate-200">{an.metric_name}</span>
                      <SeverityBadge severity={an.severity} />
                    </div>
                    <p className="text-slate-400 mt-0.5">
                      {an.detector_type} &middot; val={an.observed_value} (score={an.anomaly_score})
                    </p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </Card>
      </div>

      {/* Simulation History */}
      <Card>
        <CardHeader title="Simulation Runs" />
        <div className="divide-y divide-slate-800/80">
          {(simsQ.data || []).map((sim) => (
            <div key={sim.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 text-xs">
              <div>
                <p className="font-semibold text-white capitalize">
                  {sim.scenario.replace(/_/g, ' ')}
                </p>
                <p className="text-slate-400">
                  Intensity {sim.intensity}/10 &middot; Duration {sim.duration_seconds}s &middot; Started{' '}
                  {new Date(sim.started_at).toLocaleTimeString()}
                </p>
              </div>
              <div className="flex items-center gap-3">
                <span
                  className={`rounded-full px-2.5 py-0.5 font-medium capitalize ${
                    sim.status === 'running'
                      ? 'bg-amber-500/15 text-amber-400 border border-amber-500/30'
                      : 'bg-slate-800 text-slate-400'
                  }`}
                >
                  {sim.status}
                </span>
                {sim.status === 'running' && canMutate && (
                  <Button
                    variant="danger"
                    size="sm"
                    onClick={() => stopMutation.mutate(sim.id)}
                    disabled={stopMutation.isPending}
                  >
                    <Square className="h-3 w-3" />
                    Stop
                  </Button>
                )}
              </div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}

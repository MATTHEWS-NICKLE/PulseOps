import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { AlertTriangle, CheckCircle2, GitMerge, SearchCheck } from 'lucide-react';
import { apiRequest } from '@/api/client';
import type { Incident, PaginatedResponse, RootCauseAnalysis } from '@/types/api';
import {
  Card,
  CardHeader,
  EmptyState,
  LoadingState,
} from '@/components/ui/Primitives';

function RoleBadge({ role }: { role?: string }) {
  if (role === 'probable_root_cause') {
    return (
      <span className="rounded-md border border-rose-500/40 bg-rose-500/15 px-2 py-0.5 text-[11px] font-medium text-rose-300">
        Probable Root Cause
      </span>
    );
  }
  if (role === 'propagated_failure') {
    return (
      <span className="rounded-md border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 text-[11px] font-medium text-amber-300">
        Propagated Impact
      </span>
    );
  }
  return (
    <span className="rounded-md border border-slate-700 bg-slate-800 px-2 py-0.5 text-[11px] font-medium text-slate-300">
      Secondary Candidate
    </span>
  );
}

export function RootCausePage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [selectedIncidentId, setSelectedIncidentId] = useState<string>(
    searchParams.get('incident') || ''
  );

  const incidentsQ = useQuery({
    queryKey: ['incidents', 'rca-list'],
    queryFn: () => apiRequest<PaginatedResponse<Incident>>('/incidents?page=1&page_size=30'),
  });

  useEffect(() => {
    if (!selectedIncidentId && incidentsQ.data?.items?.length) {
      setSelectedIncidentId(incidentsQ.data.items[0].id);
    }
  }, [incidentsQ.data, selectedIncidentId]);

  const rcaQ = useQuery({
    queryKey: ['rca', selectedIncidentId],
    queryFn: () => apiRequest<RootCauseAnalysis>(`/incidents/${selectedIncidentId}/analysis`),
    enabled: Boolean(selectedIncidentId),
  });

  if (incidentsQ.isLoading) return <LoadingState message="Loading incidents for RCA..." />;

  const incidents = incidentsQ.data?.items || [];
  const rca = rcaQ.data;
  const topCandidate = rca?.most_likely_root_cause || rca?.candidates?.[0] || null;
  const propagated = rca?.downstream_affected_services || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-white">Root Cause Investigation</h1>
          <p className="text-xs text-slate-400">
            Dependency-aware causal analysis distinguishing origin failures from propagated downstream impact
          </p>
        </div>
        <select
          value={selectedIncidentId}
          onChange={(e) => {
            setSelectedIncidentId(e.target.value);
            setSearchParams({ incident: e.target.value });
          }}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100 min-w-[260px]"
        >
          {incidents.length === 0 && <option value="">No incidents available</option>}
          {incidents.map((inc) => (
            <option key={inc.id} value={inc.id}>
              {inc.title} ({inc.severity})
            </option>
          ))}
        </select>
      </div>

      {!selectedIncidentId ? (
        <EmptyState
          title="No incidents to analyze"
          description="Trigger a failure simulation in Simulation Lab to generate an incident and inspect its root cause analysis."
        />
      ) : rcaQ.isLoading ? (
        <LoadingState message="Running evidence-based root cause scoring..." />
      ) : rca ? (
        <div className="space-y-4">
          {/* Top-level Causal Summary */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card className="p-5 border-rose-500/30">
              <div className="flex items-center justify-between gap-2 mb-2">
                <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-rose-400">
                  <AlertTriangle className="h-4 w-4" />
                  <span>Most Likely Root Cause</span>
                </div>
                {topCandidate && (
                  <span className="rounded-full border border-blue-500/30 bg-blue-500/15 px-3 py-0.5 text-xs font-semibold text-blue-300">
                    {Math.round(topCandidate.confidence_score * 100)}% Confidence
                  </span>
                )}
              </div>
              {topCandidate ? (
                <>
                  <p className="text-base font-bold text-white">{topCandidate.service_name}</p>
                  <p className="text-xs text-slate-300 mt-1">{topCandidate.hypothesis}</p>
                </>
              ) : (
                <p className="text-xs text-slate-400">No root cause candidate identified.</p>
              )}
            </Card>

            <Card className="p-5 border-amber-500/20">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-amber-400 mb-2">
                <GitMerge className="h-4 w-4" />
                <span>Downstream Affected Services ({propagated.length})</span>
              </div>
              {propagated.length === 0 ? (
                <p className="text-xs text-slate-400">
                  No propagated consumer failures detected for this incident.
                </p>
              ) : (
                <div className="space-y-2">
                  {propagated.map((p) => (
                    <div
                      key={p.service_id}
                      className="rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-slate-100">{p.service_name}</span>
                        <span className="text-amber-300">
                          Impacted by {p.failing_dependencies.join(', ')}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <div className="lg:col-span-2 space-y-4">
              <Card>
                <CardHeader
                  title="Ranked Root Cause Candidates"
                  subtitle={`First detected at ${new Date(rca.first_detected_at).toLocaleString()}`}
                />
                <div className="divide-y divide-slate-800/80">
                  {rca.candidates.map((cand, idx) => (
                    <div key={cand.service_id} className="p-5 space-y-2.5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="flex h-6 w-6 items-center justify-center rounded-full bg-violet-600/20 text-xs font-bold text-violet-300">
                            #{idx + 1}
                          </span>
                          <span className="text-sm font-bold text-white">{cand.service_name}</span>
                          <RoleBadge role={cand.role} />
                        </div>
                        <span className="rounded-full border border-blue-500/30 bg-blue-500/15 px-3 py-0.5 text-xs font-semibold text-blue-300">
                          {Math.round(cand.confidence_score * 100)}% Confidence
                        </span>
                      </div>

                      <p className="text-xs text-slate-300">{cand.hypothesis}</p>

                      {cand.score_breakdown && (
                        <div className="flex flex-wrap gap-1.5 pt-0.5">
                          {Object.entries(cand.score_breakdown).map(([factor, val]) => (
                            <span
                              key={factor}
                              className="rounded border border-slate-800 bg-slate-950 px-2 py-0.5 text-[10px] font-mono text-slate-400"
                            >
                              {factor.replace(/_/g, ' ')}: {val >= 0 ? `+${val}` : val}
                            </span>
                          ))}
                        </div>
                      )}

                      <ul className="space-y-1 pt-1">
                        {cand.supporting_observations.map((obs, i) => (
                          <li key={i} className="flex items-start gap-2 text-xs text-slate-400">
                            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400 shrink-0 mt-0.5" />
                            <span>{obs}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              </Card>

              <Card>
                <CardHeader title="Correlated Error &amp; Warning Logs" />
                <div className="divide-y divide-slate-800/80 max-h-72 overflow-y-auto">
                  {rca.related_logs.length === 0 ? (
                    <p className="p-4 text-xs text-slate-400">No error logs in window.</p>
                  ) : (
                    rca.related_logs.map((lg) => (
                      <div key={lg.id} className="px-5 py-2.5 text-xs">
                        <div className="flex justify-between text-slate-400">
                          <span className="font-semibold text-rose-400">[{lg.level}]</span>
                          <span>{new Date(lg.logged_at).toLocaleTimeString()}</span>
                        </div>
                        <p className="text-slate-200 mt-0.5">{lg.message}</p>
                      </div>
                    ))
                  )}
                </div>
              </Card>
            </div>

            <Card className="h-fit">
              <CardHeader
                title="Suggested Investigation Steps"
                action={<SearchCheck className="h-4 w-4 text-violet-400" />}
              />
              <div className="p-4 space-y-2.5">
                {rca.suggested_investigation_steps.map((step, i) => (
                  <div
                    key={i}
                    className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs text-slate-300"
                  >
                    {i + 1}. {step}
                  </div>
                ))}
              </div>
            </Card>
          </div>
        </div>
      ) : null}
    </div>
  );
}

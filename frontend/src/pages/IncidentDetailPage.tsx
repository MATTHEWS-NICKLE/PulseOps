import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowLeft, MessageSquare, SearchCheck, UserCheck } from 'lucide-react';
import { apiRequest } from '@/api/client';
import { useAuth } from '@/contexts/AuthContext';
import type { IncidentDetail, User } from '@/types/api';
import {
  Button,
  Card,
  CardHeader,
  ErrorBanner,
  IncidentStatusBadge,
  LoadingState,
  SeverityBadge,
} from '@/components/ui/Primitives';

export function IncidentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { canMutate } = useAuth();
  const queryClient = useQueryClient();

  const [commentBody, setCommentBody] = useState('');
  const [resolutionNotes, setResolutionNotes] = useState('');
  const [selectedAssignee, setSelectedAssignee] = useState('');

  const incidentQ = useQuery({
    queryKey: ['incident', id],
    queryFn: () => apiRequest<IncidentDetail>(`/incidents/${id}`),
    enabled: Boolean(id),
  });

  const usersQ = useQuery({
    queryKey: ['users'],
    queryFn: () => apiRequest<User[]>('/users'),
  });

  const updateMutation = useMutation({
    mutationFn: (payload: { status?: string; severity?: string; resolution_notes?: string }) =>
      apiRequest<IncidentDetail>(`/incidents/${id}`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['incident', id] });
      void queryClient.invalidateQueries({ queryKey: ['incidents'] });
    },
  });

  const assignMutation = useMutation({
    mutationFn: (assigneeId: string) =>
      apiRequest<IncidentDetail>(`/incidents/${id}/assign`, {
        method: 'POST',
        body: JSON.stringify({ assignee_id: assigneeId }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['incident', id] });
    },
  });

  const commentMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/incidents/${id}/comments`, {
        method: 'POST',
        body: JSON.stringify({ body: commentBody, is_internal: false }),
      }),
    onSuccess: () => {
      setCommentBody('');
      void queryClient.invalidateQueries({ queryKey: ['incident', id] });
    },
  });

  if (incidentQ.isLoading) return <LoadingState message="Loading incident details..." />;
  if (incidentQ.error) return <ErrorBanner message={(incidentQ.error as Error).message} />;

  const inc = incidentQ.data!;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Link to="/incidents" className="rounded-lg border border-slate-800 p-2 hover:bg-slate-800">
            <ArrowLeft className="h-4 w-4 text-slate-300" />
          </Link>
          <div>
            <div className="flex items-center gap-2.5">
              <h1 className="text-lg font-bold text-white">{inc.title}</h1>
              <SeverityBadge severity={inc.severity} />
              <IncidentStatusBadge status={inc.status} />
            </div>
            <p className="text-xs text-slate-400 mt-0.5">
              Started {new Date(inc.started_at).toLocaleString()}
              {inc.assignee_name ? ` • Assigned to ${inc.assignee_name}` : ' • Unassigned'}
            </p>
          </div>
        </div>

        <Link to={`/root-cause?incident=${inc.id}`}>
          <Button variant="secondary" size="sm">
            <SearchCheck className="h-4 w-4 text-violet-400" />
            Root Cause Analysis
          </Button>
        </Link>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {/* Left: Description, Comments, Timeline */}
        <div className="lg:col-span-2 space-y-4">
          <Card className="p-5 space-y-3">
            <h3 className="text-sm font-semibold text-white">Summary &amp; Probable Root Cause</h3>
            <p className="text-sm text-slate-300">{inc.description}</p>
            {inc.probable_root_cause && (
              <div className="rounded-lg border border-violet-500/30 bg-violet-500/10 p-3 text-xs text-violet-200">
                <span className="font-semibold">RCA Hypothesis: </span>
                {inc.probable_root_cause}
                {inc.root_cause_confidence !== null && inc.root_cause_confidence !== undefined && (
                  <span className="ml-2 text-violet-300">
                    ({Math.round(inc.root_cause_confidence * 100)}% confidence)
                  </span>
                )}
              </div>
            )}
            {inc.resolution_notes && (
              <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-200">
                <span className="font-semibold">Resolution Notes: </span>
                {inc.resolution_notes}
              </div>
            )}
          </Card>

          <Card>
            <CardHeader title="Investigation Notes &amp; Comments" />
            <div className="p-4 space-y-3">
              {inc.comments.length === 0 ? (
                <p className="text-xs text-slate-400">No investigation notes recorded yet.</p>
              ) : (
                inc.comments.map((c) => (
                  <div key={c.id} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                    <div className="flex justify-between text-xs text-slate-400 mb-1">
                      <span className="font-medium text-slate-200">{c.author_name || 'Engineer'}</span>
                      <span>{new Date(c.created_at).toLocaleString()}</span>
                    </div>
                    <p className="text-sm text-slate-200">{c.body}</p>
                  </div>
                ))
              )}

              {canMutate && (
                <div className="pt-2 space-y-2">
                  <textarea
                    value={commentBody}
                    onChange={(e) => setCommentBody(e.target.value)}
                    placeholder="Add investigation findings or mitigation steps..."
                    rows={2}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
                  />
                  <Button
                    size="sm"
                    disabled={!commentBody.trim() || commentMutation.isPending}
                    onClick={() => commentMutation.mutate()}
                  >
                    <MessageSquare className="h-3.5 w-3.5" />
                    Add Note
                  </Button>
                </div>
              )}
            </div>
          </Card>

          <Card>
            <CardHeader title="Activity Timeline" />
            <div className="divide-y divide-slate-800/80">
              {inc.events.map((ev) => (
                <div key={ev.id} className="px-5 py-2.5 text-xs flex justify-between gap-4">
                  <span className="text-slate-200">{ev.summary}</span>
                  <span className="text-slate-500 shrink-0">
                    {new Date(ev.created_at).toLocaleTimeString()}
                  </span>
                </div>
              ))}
            </div>
          </Card>
        </div>

        {/* Right: Lifecycle Controls */}
        <div className="space-y-4">
          <Card className="p-4 space-y-4">
            <h3 className="text-sm font-semibold text-white">Lifecycle &amp; Assignment</h3>

            {canMutate ? (
              <>
                <div>
                  <label className="block text-xs text-slate-400 mb-1">Status</label>
                  <select
                    value={inc.status}
                    onChange={(e) => updateMutation.mutate({ status: e.target.value })}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
                  >
                    <option value="open">Open</option>
                    <option value="investigating">Investigating</option>
                    <option value="identified">Identified</option>
                    <option value="monitoring">Monitoring</option>
                    <option value="resolved">Resolved</option>
                    <option value="closed">Closed</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs text-slate-400 mb-1">Severity</label>
                  <select
                    value={inc.severity}
                    onChange={(e) => updateMutation.mutate({ severity: e.target.value })}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
                  >
                    <option value="critical">Critical</option>
                    <option value="high">High</option>
                    <option value="medium">Medium</option>
                    <option value="low">Low</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs text-slate-400 mb-1">Assign Responder</label>
                  <div className="flex gap-2">
                    <select
                      value={selectedAssignee || inc.assigned_to_id || ''}
                      onChange={(e) => setSelectedAssignee(e.target.value)}
                      className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-sm text-slate-100"
                    >
                      <option value="">Select user...</option>
                      {(usersQ.data || []).map((u) => (
                        <option key={u.id} value={u.id}>
                          {u.full_name} ({u.role})
                        </option>
                      ))}
                    </select>
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={!selectedAssignee || assignMutation.isPending}
                      onClick={() => assignMutation.mutate(selectedAssignee)}
                    >
                      <UserCheck className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                </div>

                <div>
                  <label className="block text-xs text-slate-400 mb-1">Resolution Notes</label>
                  <textarea
                    value={resolutionNotes}
                    onChange={(e) => setResolutionNotes(e.target.value)}
                    placeholder="Root cause fix and verification..."
                    rows={2}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
                  />
                  <Button
                    size="sm"
                    className="mt-2 w-full"
                    disabled={updateMutation.isPending}
                    onClick={() =>
                      updateMutation.mutate({
                        status: 'resolved',
                        resolution_notes: resolutionNotes || 'Resolved by engineering team.',
                      })
                    }
                  >
                    Resolve Incident
                  </Button>
                </div>
              </>
            ) : (
              <p className="text-xs text-slate-400">
                Viewer role has read-only access to incident controls.
              </p>
            )}

            <div className="border-t border-slate-800 pt-3 space-y-1.5 text-xs text-slate-400">
              <div className="flex justify-between">
                <span>Time to Acknowledge</span>
                <span className="text-slate-200">
                  {inc.time_to_acknowledge_seconds !== null && inc.time_to_acknowledge_seconds !== undefined
                    ? `${inc.time_to_acknowledge_seconds}s`
                    : '—'}
                </span>
              </div>
              <div className="flex justify-between">
                <span>Time to Resolve</span>
                <span className="text-slate-200">
                  {inc.time_to_resolve_seconds !== null && inc.time_to_resolve_seconds !== undefined
                    ? `${inc.time_to_resolve_seconds}s`
                    : '—'}
                </span>
              </div>
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}

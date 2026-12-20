import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiRequest } from '@/api/client';
import { useAuth } from '@/contexts/AuthContext';
import type { NotificationPreference, Service } from '@/types/api';
import { Button, Card, CardHeader, LoadingState } from '@/components/ui/Primitives';

export function SettingsPage() {
  const { user, refreshUser, canMutate, isAdmin } = useAuth();
  const queryClient = useQueryClient();

  const [fullName, setFullName] = useState(user?.full_name || '');
  const [jobTitle, setJobTitle] = useState(user?.job_title || '');
  const [retentionDays, setRetentionDays] = useState(30);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  const prefQ = useQuery({
    queryKey: ['notification-preferences'],
    queryFn: () => apiRequest<NotificationPreference>('/auth/preferences'),
  });

  const servicesQ = useQuery({
    queryKey: ['services'],
    queryFn: () => apiRequest<Service[]>('/services'),
  });

  useEffect(() => {
    if (user) {
      setFullName(user.full_name);
      setJobTitle(user.job_title || '');
    }
  }, [user]);

  const profileMutation = useMutation({
    mutationFn: () =>
      apiRequest('/auth/me', {
        method: 'PATCH',
        body: JSON.stringify({ full_name: fullName, job_title: jobTitle }),
      }),
    onSuccess: async () => {
      await refreshUser();
      setSavedNotice('Profile updated.');
    },
  });

  const prefMutation = useMutation({
    mutationFn: (payload: Partial<NotificationPreference>) =>
      apiRequest('/auth/preferences', {
        method: 'PATCH',
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['notification-preferences'] });
      setSavedNotice('Notification preferences saved.');
    },
  });

  const thresholdMutation = useMutation({
    mutationFn: ({ id, latency }: { id: string; latency: number }) =>
      apiRequest(`/services/${id}/thresholds`, {
        method: 'PATCH',
        body: JSON.stringify({ latency_threshold_ms: latency }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['services'] });
      setSavedNotice('Detection threshold updated.');
    },
  });

  const retentionMutation = useMutation({
    mutationFn: () =>
      apiRequest<{ deleted_records: number }>(
        `/telemetry/retention/cleanup?retention_days=${retentionDays}`,
        { method: 'POST' }
      ),
    onSuccess: (res) => {
      setSavedNotice(`Retention cleanup executed (${res.deleted_records} old records removed).`);
    },
  });

  if (prefQ.isLoading || servicesQ.isLoading) return <LoadingState message="Loading settings..." />;

  const pref = prefQ.data!;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-white">Platform Settings</h1>
        <p className="text-xs text-slate-400">
          Manage your profile, notification channels, detection thresholds, and metric retention
        </p>
      </div>

      {savedNotice && (
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2 text-xs text-emerald-300">
          {savedNotice}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader title="Profile Settings" />
          <div className="p-4 space-y-3">
            <div>
              <label className="block text-xs text-slate-400 mb-1">Full Name</label>
              <input
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Job Title</label>
              <input
                value={jobTitle}
                onChange={(e) => setJobTitle(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              />
            </div>
            <Button size="sm" onClick={() => profileMutation.mutate()}>
              Save Profile
            </Button>
          </div>
        </Card>

        <Card>
          <CardHeader title="Notification Preferences" />
          <div className="p-4 space-y-3 text-sm">
            <label className="flex items-center justify-between cursor-pointer">
              <span className="text-slate-200">Email Alerts</span>
              <input
                type="checkbox"
                checked={pref.email_enabled}
                onChange={(e) => prefMutation.mutate({ email_enabled: e.target.checked })}
                className="accent-blue-500"
              />
            </label>
            <label className="flex items-center justify-between cursor-pointer">
              <span className="text-slate-200">Slack Webhook Alerts</span>
              <input
                type="checkbox"
                checked={pref.slack_enabled}
                onChange={(e) => prefMutation.mutate({ slack_enabled: e.target.checked })}
                className="accent-blue-500"
              />
            </label>
            <label className="flex items-center justify-between cursor-pointer">
              <span className="text-slate-200">Critical Incidents Only</span>
              <input
                type="checkbox"
                checked={pref.critical_only}
                onChange={(e) => prefMutation.mutate({ critical_only: e.target.checked })}
                className="accent-blue-500"
              />
            </label>
          </div>
        </Card>

        <Card>
          <CardHeader title="Detection Latency Thresholds (ms)" />
          <div className="divide-y divide-slate-800/80">
            {(servicesQ.data || []).map((svc) => (
              <div key={svc.id} className="flex items-center justify-between px-5 py-3 text-xs">
                <span className="text-slate-200 font-medium">{svc.name}</span>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-slate-300">{svc.latency_threshold_ms}ms</span>
                  {canMutate && (
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() =>
                        thresholdMutation.mutate({
                          id: svc.id,
                          latency: svc.latency_threshold_ms === 400 ? 350 : 400,
                        })
                      }
                    >
                      Toggle 350/400
                    </Button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader title="Metric Retention Policy" />
          <div className="p-4 space-y-3 text-xs">
            <p className="text-slate-400">
              Prune time-series metrics and logs older than the configured retention window.
            </p>
            <div className="flex items-center gap-3">
              <input
                type="number"
                min={1}
                max={365}
                value={retentionDays}
                onChange={(e) => setRetentionDays(Number(e.target.value))}
                className="w-24 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-slate-100"
              />
              <span className="text-slate-300">days</span>
              {isAdmin && (
                <Button size="sm" variant="secondary" onClick={() => retentionMutation.mutate()}>
                  Run Retention Cleanup
                </Button>
              )}
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}

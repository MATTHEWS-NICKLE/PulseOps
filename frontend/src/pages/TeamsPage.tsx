import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiRequest } from '@/api/client';
import { useAuth } from '@/contexts/AuthContext';
import type { User, UserRole } from '@/types/api';
import { Card, CardHeader, LoadingState } from '@/components/ui/Primitives';

interface Team {
  id: string;
  name: string;
  description?: string | null;
  on_call_email?: string | null;
}

export function TeamsPage() {
  const { isAdmin } = useAuth();
  const queryClient = useQueryClient();

  const usersQ = useQuery({
    queryKey: ['users'],
    queryFn: () => apiRequest<User[]>('/users'),
  });

  const teamsQ = useQuery({
    queryKey: ['teams'],
    queryFn: () => apiRequest<Team[]>('/teams'),
  });

  const roleMutation = useMutation({
    mutationFn: ({ userId, role }: { userId: string; role: UserRole }) =>
      apiRequest<User>(`/users/${userId}/role`, {
        method: 'PATCH',
        body: JSON.stringify({ role }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['users'] });
    },
  });

  if (usersQ.isLoading || teamsQ.isLoading) return <LoadingState message="Loading team directory..." />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-white">Team Management</h1>
        <p className="text-xs text-slate-400">
          Manage engineering responders, on-call teams, and role-based access control
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title="Platform Users" />
          <div className="divide-y divide-slate-800/80">
            {(usersQ.data || []).map((u) => (
              <div key={u.id} className="flex items-center justify-between px-5 py-3 text-sm">
                <div>
                  <p className="font-medium text-white">{u.full_name}</p>
                  <p className="text-xs text-slate-400">
                    {u.email} &middot; {u.job_title || 'Engineer'}
                  </p>
                </div>
                {isAdmin ? (
                  <select
                    value={u.role}
                    onChange={(e) =>
                      roleMutation.mutate({ userId: u.id, role: e.target.value as UserRole })
                    }
                    className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-slate-100 capitalize"
                  >
                    <option value="admin">Admin</option>
                    <option value="engineer">Engineer</option>
                    <option value="viewer">Viewer</option>
                  </select>
                ) : (
                  <span className="rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-slate-300 capitalize">
                    {u.role}
                  </span>
                )}
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader title="On-Call Teams" />
          <div className="p-4 space-y-3">
            {(teamsQ.data || []).map((t) => (
              <div key={t.id} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                <p className="text-sm font-semibold text-white">{t.name}</p>
                <p className="text-xs text-slate-400 mt-1">{t.description}</p>
                {t.on_call_email && (
                  <p className="text-[11px] text-blue-400 mt-1">{t.on_call_email}</p>
                )}
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}

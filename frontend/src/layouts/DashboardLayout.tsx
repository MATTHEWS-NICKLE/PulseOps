import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  Activity,
  AlertOctagon,
  Bot,
  FileBarChart,
  FlaskConical,
  GitBranch,
  LayoutDashboard,
  LogOut,
  SearchCheck,
  Server,
  Settings,
  Users,
  Wifi,
  WifiOff,
} from 'lucide-react';
import { clsx } from 'clsx';
import { useAuth } from '@/contexts/AuthContext';
import { usePulseOpsWebSocket } from '@/hooks/useWebSocket';

const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: LayoutDashboard },
  { to: '/services', label: 'Services', icon: Server },
  { to: '/dependencies', label: 'Dependency Map', icon: GitBranch },
  { to: '/incidents', label: 'Incident Center', icon: AlertOctagon },
  { to: '/root-cause', label: 'Root Cause', icon: SearchCheck },
  { to: '/simulations', label: 'Simulation Lab', icon: FlaskConical },
  { to: '/assistant', label: 'AI Assistant', icon: Bot },
  { to: '/teams', label: 'Team Management', icon: Users },
  { to: '/reports', label: 'Reports', icon: FileBarChart },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export function DashboardLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const { connected } = usePulseOpsWebSocket(Boolean(user));

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  return (
    <div className="flex min-h-screen bg-slate-950 text-slate-100">
      {/* Sidebar */}
      <aside className="hidden w-64 shrink-0 border-r border-slate-800/80 bg-slate-900/60 lg:flex lg:flex-col">
        <div className="flex h-16 items-center gap-2.5 border-b border-slate-800/80 px-5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600/20 border border-blue-500/40">
            <Activity className="h-4 w-4 text-blue-400" />
          </div>
          <div>
            <span className="text-sm font-bold tracking-tight text-white">PULSEOPS</span>
            <p className="text-[10px] uppercase tracking-wider text-slate-400">Observability</p>
          </div>
        </div>

        <nav className="flex-1 space-y-1 p-3 overflow-y-auto">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              className={({ isActive }) =>
                clsx(
                  'flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors',
                  isActive
                    ? 'bg-blue-600/15 text-blue-400 border border-blue-500/30'
                    : 'text-slate-400 hover:bg-slate-800/60 hover:text-slate-200 border border-transparent'
                )
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-slate-800/80 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400 mb-3">
            <span className="flex items-center gap-1.5">
              {connected ? (
                <>
                  <Wifi className="h-3.5 w-3.5 text-emerald-400" />
                  <span className="text-emerald-400">Live Stream</span>
                </>
              ) : (
                <>
                  <WifiOff className="h-3.5 w-3.5 text-slate-500" />
                  <span>Polling Mode</span>
                </>
              )}
            </span>
          </div>
          <div className="flex items-center justify-between gap-2">
            <div className="min-w-0">
              <p className="truncate text-xs font-medium text-slate-200">{user?.full_name}</p>
              <p className="truncate text-[11px] text-slate-400 capitalize">{user?.role}</p>
            </div>
            <button
              onClick={handleLogout}
              title="Sign out"
              className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-rose-400 cursor-pointer"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex flex-1 flex-col min-w-0">
        <header className="flex h-14 items-center justify-between border-b border-slate-800/80 bg-slate-900/40 px-4 lg:px-6">
          <div className="flex items-center gap-2 lg:hidden">
            <Activity className="h-5 w-5 text-blue-400" />
            <span className="font-bold text-sm">PULSEOPS</span>
          </div>
          <div className="hidden lg:block text-xs text-slate-400">
            Production Incident Detection &amp; Root Cause Investigation Platform
          </div>
          <div className="flex items-center gap-3">
            <span className="rounded-full border border-violet-500/30 bg-violet-500/10 px-2.5 py-0.5 text-xs font-medium text-violet-300 capitalize">
              Role: {user?.role}
            </span>
            <button
              onClick={handleLogout}
              className="lg:hidden text-xs text-slate-400 hover:text-rose-400"
            >
              Sign out
            </button>
          </div>
        </header>

        {/* Mobile Nav */}
        <div className="flex gap-1 overflow-x-auto border-b border-slate-800/80 bg-slate-900/30 px-3 py-2 lg:hidden">
          {NAV_ITEMS.map(({ to, label }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              className={({ isActive }) =>
                clsx(
                  'shrink-0 rounded-md px-2.5 py-1 text-xs font-medium',
                  isActive ? 'bg-blue-600/20 text-blue-400' : 'text-slate-400'
                )
              }
            >
              {label}
            </NavLink>
          ))}
        </div>

        <main className="flex-1 p-4 lg:p-6 overflow-y-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}

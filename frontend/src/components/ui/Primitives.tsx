import React from 'react';
import { Loader2, AlertTriangle, Inbox } from 'lucide-react';
import { clsx } from 'clsx';

export function Card({
  children,
  className = '',
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={clsx(
        'rounded-xl border border-slate-800/80 bg-slate-900/80 shadow-sm backdrop-blur-sm',
        className
      )}
    >
      {children}
    </div>
  );
}

export function CardHeader({
  title,
  subtitle,
  action,
}: {
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex items-center justify-between border-b border-slate-800/80 px-5 py-3.5">
      <div>
        <h3 className="text-sm font-semibold text-slate-100">{title}</h3>
        {subtitle && <p className="text-xs text-slate-400 mt-0.5">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}

export function HealthBadge({ status }: { status: string }) {
  const styles: Record<string, string> = {
    healthy: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30',
    degraded: 'bg-amber-500/15 text-amber-400 border-amber-500/30',
    down: 'bg-rose-500/15 text-rose-400 border-rose-500/30',
  };
  const dotStyles: Record<string, string> = {
    healthy: 'bg-emerald-400',
    degraded: 'bg-amber-400',
    down: 'bg-rose-400',
  };
  const key = status.toLowerCase();
  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize',
        styles[key] || 'bg-slate-800 text-slate-300 border-slate-700'
      )}
    >
      <span className={clsx('h-1.5 w-1.5 rounded-full', dotStyles[key] || 'bg-slate-400')} />
      {status}
    </span>
  );
}

export function SeverityBadge({ severity }: { severity: string }) {
  const styles: Record<string, string> = {
    critical: 'bg-rose-500/15 text-rose-400 border-rose-500/30',
    high: 'bg-orange-500/15 text-orange-400 border-orange-500/30',
    medium: 'bg-amber-500/15 text-amber-400 border-amber-500/30',
    low: 'bg-blue-500/15 text-blue-400 border-blue-500/30',
  };
  return (
    <span
      className={clsx(
        'inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium capitalize',
        styles[severity.toLowerCase()] || 'bg-slate-800 text-slate-300 border-slate-700'
      )}
    >
      {severity}
    </span>
  );
}

export function IncidentStatusBadge({ status }: { status: string }) {
  const styles: Record<string, string> = {
    open: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
    investigating: 'bg-violet-500/15 text-violet-300 border-violet-500/30',
    identified: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
    monitoring: 'bg-blue-500/15 text-blue-300 border-blue-500/30',
    resolved: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
    closed: 'bg-slate-700/40 text-slate-400 border-slate-600/40',
  };
  return (
    <span
      className={clsx(
        'inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium capitalize',
        styles[status.toLowerCase()] || 'bg-slate-800 text-slate-300 border-slate-700'
      )}
    >
      {status}
    </span>
  );
}

export function Button({
  children,
  variant = 'primary',
  size = 'md',
  className = '',
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'danger' | 'ghost';
  size?: 'sm' | 'md';
}) {
  const variants = {
    primary: 'bg-blue-600 hover:bg-blue-500 text-white border-transparent',
    secondary: 'bg-slate-800 hover:bg-slate-700 text-slate-100 border-slate-700',
    danger: 'bg-rose-600 hover:bg-rose-500 text-white border-transparent',
    ghost: 'bg-transparent hover:bg-slate-800 text-slate-300 border-transparent',
  };
  const sizes = {
    sm: 'px-2.5 py-1.5 text-xs',
    md: 'px-3.5 py-2 text-sm',
  };
  return (
    <button
      className={clsx(
        'inline-flex items-center justify-center gap-1.5 rounded-lg border font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer',
        variants[variant],
        sizes[size],
        className
      )}
      {...props}
    >
      {children}
    </button>
  );
}

export function LoadingState({ message = 'Loading telemetry...' }: { message?: string }) {
  return (
    <div className="flex flex-col items-center justify-center py-12 text-slate-400">
      <Loader2 className="h-6 w-6 animate-spin text-blue-400 mb-2" />
      <p className="text-sm">{message}</p>
    </div>
  );
}

export function EmptyState({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <div className="flex flex-col items-center justify-center py-12 text-center px-4">
      <Inbox className="h-8 w-8 text-slate-500 mb-2" />
      <p className="text-sm font-medium text-slate-200">{title}</p>
      <p className="text-xs text-slate-400 mt-1 max-w-md">{description}</p>
    </div>
  );
}

export function ErrorBanner({ message }: { message: string }) {
  return (
    <div className="flex items-center gap-2 rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
      <AlertTriangle className="h-4 w-4 shrink-0 text-rose-400" />
      <span>{message}</span>
    </div>
  );
}

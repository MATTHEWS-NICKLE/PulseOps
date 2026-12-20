import { useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { apiRequest, getStoredToken } from '@/api/client';

export function usePulseOpsWebSocket(enabled: boolean) {
  const [connected, setConnected] = useState(false);
  const queryClient = useQueryClient();

  useEffect(() => {
    if (!enabled) return;

    const token = getStoredToken();
    if (!token) return;
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const baseWsUrl =
      import.meta.env.VITE_WS_URL || `${protocol}//${window.location.host}/ws`;

    let ws: WebSocket | null = null;
    let reconnectTimer: number | undefined;
    let cancelled = false;

    const connect = async () => {
      if (cancelled) return;
      try {
        const { ticket } = await apiRequest<{ ticket: string; expires_in: number }>(
          '/auth/ws-ticket',
          { method: 'POST' }
        );
        if (cancelled) return;

        const wsUrl = `${baseWsUrl}?ticket=${encodeURIComponent(ticket)}`;
        ws = new WebSocket(wsUrl);
        ws.onopen = () => setConnected(true);
        ws.onclose = () => {
          setConnected(false);
          if (!cancelled) {
            reconnectTimer = window.setTimeout(() => void connect(), 4000);
          }
        };
        ws.onerror = () => {
          setConnected(false);
        };
        ws.onmessage = (event) => {
          try {
            const msg = JSON.parse(event.data);
            if (msg.type === 'telemetry_update') {
              void queryClient.invalidateQueries({ queryKey: ['metrics-summary'] });
              void queryClient.invalidateQueries({ queryKey: ['services'] });
              void queryClient.invalidateQueries({ queryKey: ['metrics'] });
            } else if (msg.type === 'incident_updated') {
              void queryClient.invalidateQueries({ queryKey: ['incidents'] });
              void queryClient.invalidateQueries({ queryKey: ['reports-summary'] });
            } else if (msg.type === 'simulation_updated') {
              void queryClient.invalidateQueries({ queryKey: ['simulations'] });
              void queryClient.invalidateQueries({ queryKey: ['services'] });
              void queryClient.invalidateQueries({ queryKey: ['incidents'] });
              void queryClient.invalidateQueries({ queryKey: ['anomalies'] });
            }
          } catch {
            // ignore malformed ws message
          }
        };
      } catch {
        setConnected(false);
        if (!cancelled) {
          reconnectTimer = window.setTimeout(() => void connect(), 5000);
        }
      }
    };

    void connect();

    return () => {
      cancelled = true;
      if (reconnectTimer) window.clearTimeout(reconnectTimer);
      ws?.close();
    };
  }, [enabled, queryClient]);

  return { connected };
}

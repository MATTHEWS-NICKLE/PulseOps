import { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Bot, Send } from 'lucide-react';
import { apiRequest } from '@/api/client';
import type { AssistantResponse, Incident, PaginatedResponse } from '@/types/api';
import { Button, Card, CardHeader } from '@/components/ui/Primitives';

const SUGGESTED_QUESTIONS = [
  'What caused the latest incident?',
  'Which services were affected?',
  'What evidence supports the root cause?',
  'What should I investigate next?',
];

interface ChatTurn {
  question: string;
  response: AssistantResponse;
}

export function AssistantPage() {
  const [question, setQuestion] = useState('');
  const [incidentId, setIncidentId] = useState('');
  const [history, setHistory] = useState<ChatTurn[]>([]);

  const incidentsQ = useQuery({
    queryKey: ['incidents', 'assistant'],
    queryFn: () => apiRequest<PaginatedResponse<Incident>>('/incidents?page=1&page_size=20'),
  });

  const askMutation = useMutation({
    mutationFn: (q: string) =>
      apiRequest<AssistantResponse>('/assistant/query', {
        method: 'POST',
        body: JSON.stringify({
          question: q,
          incident_id: incidentId || null,
        }),
      }),
    onSuccess: (res, q) => {
      setHistory((prev) => [...prev, { question: q, response: res }]);
      setQuestion('');
    },
  });

  const handleAsk = (q: string) => {
    if (!q.trim() || askMutation.isPending) return;
    askMutation.mutate(q.trim());
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-white">AI Incident Assistant</h1>
          <p className="text-xs text-slate-400">
            Evidence-grounded investigation assistant backed by stored incidents, metrics, and logs
          </p>
        </div>
        <select
          value={incidentId}
          onChange={(e) => setIncidentId(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100 min-w-[240px]"
        >
          <option value="">Latest Incident (Auto)</option>
          {(incidentsQ.data?.items || []).map((inc) => (
            <option key={inc.id} value={inc.id}>
              {inc.title}
            </option>
          ))}
        </select>
      </div>

      <Card className="p-4">
        <p className="text-xs font-medium text-slate-400 mb-2">Suggested Questions</p>
        <div className="flex flex-wrap gap-2">
          {SUGGESTED_QUESTIONS.map((sq) => (
            <Button
              key={sq}
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => handleAsk(sq)}
            >
              {sq}
            </Button>
          ))}
        </div>
      </Card>

      <div className="space-y-4">
        {history.map((turn, idx) => (
          <Card key={idx} className="p-5 space-y-3">
            <div className="text-sm font-semibold text-blue-400">You: {turn.question}</div>
            <div className="flex items-start gap-2.5 text-sm text-slate-200 whitespace-pre-line">
              <Bot className="h-5 w-5 text-violet-400 shrink-0 mt-0.5" />
              <div className="space-y-3 flex-1">
                <p>{turn.response.answer}</p>
                {turn.response.references.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {turn.response.references.map((ref, i) => (
                      <span
                        key={i}
                        className="rounded-md border border-slate-700 bg-slate-950 px-2 py-0.5 text-[11px] text-slate-300"
                      >
                        [{ref.type}] {ref.label}
                      </span>
                    ))}
                  </div>
                )}
                <p className="text-[11px] text-slate-500">Mode: {turn.response.mode}</p>
              </div>
            </div>
          </Card>
        ))}
      </div>

      <Card className="p-4">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            handleAsk(question);
          }}
          className="flex gap-2"
        >
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask about root cause, affected services, logs, or next investigation steps..."
            className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-blue-500 focus:outline-none"
          />
          <Button type="submit" disabled={!question.trim() || askMutation.isPending}>
            <Send className="h-4 w-4" />
            {askMutation.isPending ? 'Analyzing...' : 'Ask'}
          </Button>
        </form>
      </Card>
    </div>
  );
}

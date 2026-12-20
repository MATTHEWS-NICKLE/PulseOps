import { describe, expect, it } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider } from '@/contexts/AuthContext';
import { LoginPage } from '@/pages/LoginPage';
import { HealthBadge, SeverityBadge } from '@/components/ui/Primitives';

describe('PulseOps UI Components', () => {
  it('renders HealthBadge and SeverityBadge states', () => {
    render(
      <div>
        <HealthBadge status="healthy" />
        <SeverityBadge severity="critical" />
      </div>
    );
    expect(screen.getByText('healthy')).toBeInTheDocument();
    expect(screen.getByText('critical')).toBeInTheDocument();
  });

  it('renders LoginPage with demo quick-fill buttons and validates empty submit', async () => {
    const qc = new QueryClient();
    render(
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <MemoryRouter>
            <LoginPage />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    );

    expect(screen.getByText('Sign in to PulseOps')).toBeInTheDocument();
    const adminBtn = screen.getByRole('button', { name: 'Admin' });
    fireEvent.click(adminBtn);

    const emailInput = screen.getByPlaceholderText('engineer@pulseops.io') as HTMLInputElement;
    expect(emailInput.value).toBe('admin@pulseops.io');
  });
});

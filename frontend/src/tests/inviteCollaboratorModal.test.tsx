import '@testing-library/jest-dom/vitest';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { InviteCollaboratorModal } from '../components/common/InviteCollaboratorModal';
import { projectsApi, teamApi } from '../services/api';

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    user: { id: 'owner-1', email: 'owner@gmail.com', name: 'Owner User', username: 'owner' },
  }),
}));

vi.mock('../services/api', async () => {
  const actual = await vi.importActual<typeof import('../services/api')>('../services/api');
  return {
    ...actual,
    projectsApi: {
      ...actual.projectsApi,
      invite: vi.fn(),
      resendInvitation: vi.fn(),
    },
    teamApi: {
      ...actual.teamApi,
      createInvitation: vi.fn(),
      resendInvitation: vi.fn(),
    },
  };
});

describe('InviteCollaboratorModal', () => {
  afterEach(() => cleanup());
  beforeEach(() => vi.clearAllMocks());

  it('sends workspace-level invitation when user has zero projects and prevents self-invite', async () => {
    vi.mocked(teamApi.createInvitation).mockResolvedValue({
      id: 'inv-ws-1',
      project_id: null,
      email: 'devb@gmail.com',
      invited_email: 'devb@gmail.com',
      role: 'editor',
      assigned_role: 'editor',
      status: 'pending',
      invited_by: 'owner-1',
      created_at: '2026-12-04T10:00:00Z',
      invite_url: 'http://localhost:5173/invitations/accept?token=tok123',
      email_dispatched: true,
      email_delivery_status: 'sent',
      email_provider: 'supabase_auth',
    });

    const onSent = vi.fn();
    render(
      <InviteCollaboratorModal
        open={true}
        onClose={vi.fn()}
        projects={[]}
        onSent={onSent}
      />
    );

    // Self-invite validation
    const emailInput = screen.getByPlaceholderText('collaborator@gmail.com');
    fireEvent.change(emailInput, { target: { value: 'owner@gmail.com' } });
    fireEvent.click(screen.getByRole('button', { name: /Send Invitation/i }));
    expect(
      await screen.findByText(/cannot invite yourself/i)
    ).toBeInTheDocument();
    expect(teamApi.createInvitation).not.toHaveBeenCalled();

    // Valid workspace invite as Viewer
    fireEvent.change(emailInput, { target: { value: 'devb@gmail.com' } });
    fireEvent.click(screen.getByLabelText(/Viewer/i));
    fireEvent.click(screen.getByRole('button', { name: /Send Invitation/i }));

    await waitFor(() => {
      expect(teamApi.createInvitation).toHaveBeenCalledWith('devb@gmail.com', 'viewer', null);
      expect(onSent).toHaveBeenCalled();
    });
    expect(await screen.findByText(/Invitation Email Sent via Gmail SMTP/i)).toBeInTheDocument();
  });

  it('surfaces duplicate invitation errors from backend cleanly', async () => {
    vi.mocked(projectsApi.invite).mockRejectedValue({
      response: {
        data: { detail: 'A pending invitation has already been sent to this email address.' },
      },
    });

    render(
      <InviteCollaboratorModal
        open={true}
        onClose={vi.fn()}
        projects={[
          {
            id: 'proj-1',
            name: 'CodeSync App',
            description: '',
            icon: 'code',
            owner_id: 'owner-1',
            visibility: 'private',
            programming_language: 'Python',
            template: 'Blank',
            status: 'active',
            current_revision: 1,
            user_role: 'owner',
            collaborators: [],
            file_count: 1,
            created_at: '2026-12-04T10:00:00Z',
            updated_at: '2026-12-04T10:00:00Z',
          },
        ]}
      />
    );

    fireEvent.change(screen.getByPlaceholderText('collaborator@gmail.com'), {
      target: { value: 'dup@gmail.com' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Send Invitation/i }));

    expect(
      await screen.findByText('A pending invitation has already been sent to this email address.')
    ).toBeInTheDocument();
  });
});

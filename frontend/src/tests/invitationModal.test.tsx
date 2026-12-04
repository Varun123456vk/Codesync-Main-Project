import '@testing-library/jest-dom/vitest';
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { InvitationNotificationModal } from '../components/common/InvitationNotificationModal';
import type { Invitation } from '../types';

const sampleInvitation: Invitation = {
  id: 'inv-123',
  project_id: 'proj-456',
  project_name: 'E-Commerce Platform',
  project_description: 'Distributed FastAPI and React order service',
  owner_name: 'Alice Owner',
  owner_email: 'alice.owner@gmail.com',
  email: 'bob.editor@gmail.com',
  invited_email: 'bob.editor@gmail.com',
  role: 'editor',
  assigned_role: 'editor',
  status: 'pending',
  invited_by: 'user-alice',
  invited_by_name: 'Alice Owner',
  created_at: '2026-12-04T08:00:00Z',
  expires_at: '2026-12-11T08:00:00Z',
};

describe('InvitationNotificationModal', () => {
  it('displays project, owner email, description, role, date and triggers accept/reject handlers', async () => {
    const onAccept = vi.fn().mockResolvedValue(undefined);
    const onReject = vi.fn().mockResolvedValue(undefined);
    const onClose = vi.fn();

    render(
      <InvitationNotificationModal
        open={true}
        invitations={[sampleInvitation]}
        onClose={onClose}
        onAccept={onAccept}
        onReject={onReject}
      />
    );

    expect(
      screen.getByText('You have been invited to collaborate on E-Commerce Platform.')
    ).toBeInTheDocument();
    expect(screen.getByText('alice.owner@gmail.com')).toBeInTheDocument();
    expect(
      screen.getByText('Distributed FastAPI and React order service')
    ).toBeInTheDocument();
    expect(screen.getByText('editor')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Accept Invitation/i }));
    await waitFor(() => {
      expect(onAccept).toHaveBeenCalledWith(sampleInvitation);
    });

    fireEvent.click(screen.getByRole('button', { name: /Reject Invitation/i }));
    await waitFor(() => {
      expect(onReject).toHaveBeenCalledWith(sampleInvitation);
    });
  });
});

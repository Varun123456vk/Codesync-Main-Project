import '@testing-library/jest-dom/vitest';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { EmailIntegrationSettings } from '../components/integrations/EmailIntegrationSettings';
import { emailIntegrationsApi } from '../services/api';

vi.mock('../services/api', async () => {
  const actual = await vi.importActual<typeof import('../services/api')>('../services/api');
  return {
    ...actual,
    emailIntegrationsApi: {
      list: vi.fn(),
      startConnect: vi.fn(),
      disconnect: vi.fn(),
      profile: vi.fn(),
      refresh: vi.fn(),
      send: vi.fn(),
      listMessages: vi.fn(),
      getMessage: vi.fn(),
    },
  };
});

describe('EmailIntegrationSettings UI', () => {
  afterEach(() => {
    cleanup();
  });

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders Gmail & Outlook cards, multiple connected accounts, compose send, inbox view, and disconnect confirmation', async () => {
    vi.mocked(emailIntegrationsApi.list).mockResolvedValue({
      encryption_configured: true,
      providers: [
        { provider: 'gmail', configured: true, missing_env_vars: [] },
        { provider: 'outlook', configured: true, missing_env_vars: [] },
      ],
      accounts: [
        {
          id: 'acct-gmail-1',
          user_id: 'user-1',
          provider: 'gmail',
          email_address: 'alice@gmail.com',
          display_name: 'Alice Gmail',
          scopes: ['https://www.googleapis.com/auth/gmail.send'],
          connection_status: 'connected',
          created_at: '2026-12-04T09:00:00Z',
          updated_at: '2026-12-04T09:00:00Z',
          last_synced_at: '2026-12-04T09:05:00Z',
        },
        {
          id: 'acct-outlook-1',
          user_id: 'user-1',
          provider: 'outlook',
          email_address: 'alice@outlook.com',
          display_name: 'Alice Outlook',
          scopes: ['Mail.Send', 'Mail.Read'],
          connection_status: 'expired',
          created_at: '2026-12-04T09:00:00Z',
          updated_at: '2026-12-04T09:00:00Z',
        },
      ],
    });

    vi.mocked(emailIntegrationsApi.send).mockResolvedValue({
      success: true,
      provider: 'gmail',
      integration_id: 'acct-gmail-1',
      message_id: 'msg-sent-1',
      from_email: 'alice@gmail.com',
      to: ['bob@gmail.com'],
      sent_at: '2026-12-04T10:00:00Z',
      detail: 'Email submitted via Gmail (alice@gmail.com).',
    });

    vi.mocked(emailIntegrationsApi.listMessages).mockResolvedValue({
      integration_id: 'acct-gmail-1',
      provider: 'gmail',
      email_address: 'alice@gmail.com',
      synced_at: '2026-12-04T10:01:00Z',
      messages: [
        {
          id: 'inbox-1',
          subject: 'Welcome to CodeSync',
          sender_name: 'Bob',
          sender_email: 'bob@gmail.com',
          to: ['alice@gmail.com'],
          snippet: 'Preview of inbox message',
          is_read: false,
          has_attachments: false,
        },
      ],
    });

    vi.mocked(emailIntegrationsApi.getMessage).mockResolvedValue({
      integration_id: 'acct-gmail-1',
      provider: 'gmail',
      id: 'inbox-1',
      subject: 'Welcome to CodeSync',
      sender_name: 'Bob',
      sender_email: 'bob@gmail.com',
      to: ['alice@gmail.com'],
      cc: [],
      snippet: 'Preview of inbox message',
      is_read: false,
      has_attachments: false,
      text_body: 'Hello from Bob!',
      attachments: [],
    });

    vi.mocked(emailIntegrationsApi.disconnect).mockResolvedValue({
      id: 'acct-gmail-1',
      user_id: 'user-1',
      provider: 'gmail',
      email_address: 'alice@gmail.com',
      scopes: [],
      connection_status: 'disconnected',
      created_at: '2026-12-04T09:00:00Z',
      updated_at: '2026-12-04T10:05:00Z',
    });

    render(
      <MemoryRouter initialEntries={['/settings?tab=integrations']}>
        <EmailIntegrationSettings />
      </MemoryRouter>
    );

    expect(await screen.findByText('alice@gmail.com')).toBeInTheDocument();
    expect(screen.getByText('alice@outlook.com')).toBeInTheDocument();
    expect(screen.getAllByText('Connection expired').length).toBeGreaterThanOrEqual(1);

    // Test Composer view
    fireEvent.click(screen.getByRole('button', { name: /Compose Email/i }));
    fireEvent.change(
      screen.getByPlaceholderText(/teammate@gmail\.com/i),
      { target: { value: 'bob@gmail.com' } }
    );
    fireEvent.change(
      screen.getByPlaceholderText(/Subject line/i),
      { target: { value: 'Hello Bob' } }
    );
    fireEvent.change(
      screen.getByPlaceholderText(/Write your message/i),
      { target: { value: 'Test body from UI' } }
    );
    fireEvent.click(screen.getByRole('button', { name: /^Send Email$/i }));

    await waitFor(() => {
      expect(emailIntegrationsApi.send).toHaveBeenCalledWith(
        'acct-gmail-1',
        expect.objectContaining({
          to: ['bob@gmail.com'],
          subject: 'Hello Bob',
          text_body: 'Test body from UI',
        })
      );
    });
    expect(await screen.findByText(/Email submitted via Gmail/i)).toBeInTheDocument();

    // Test Inbox reader view (top workspace tab button)
    const inboxTab = screen.getAllByRole('button', { name: /^Inbox$/i })[0];
    fireEvent.click(inboxTab);
    expect(await screen.findByText('Welcome to CodeSync')).toBeInTheDocument();
    fireEvent.click(screen.getByText('Welcome to CodeSync'));
    expect(await screen.findByText('Hello from Bob!')).toBeInTheDocument();

    // Test Disconnect confirmation dialog
    fireEvent.click(screen.getAllByRole('button', { name: /Disconnect/i })[0]);
    expect(await screen.findByText(/Are you sure you want to disconnect/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Disconnect Account/i }));

    await waitFor(() => {
      expect(emailIntegrationsApi.disconnect).toHaveBeenCalledWith('acct-gmail-1');
    });
  });

  it('displays backend configuration notice honestly when OAuth or encryption env vars are missing', async () => {
    vi.mocked(emailIntegrationsApi.list).mockResolvedValue({
      encryption_configured: false,
      providers: [
        {
          provider: 'gmail',
          configured: false,
          missing_env_vars: ['GOOGLE_CLIENT_ID', 'GOOGLE_CLIENT_SECRET'],
        },
        {
          provider: 'outlook',
          configured: false,
          missing_env_vars: ['MICROSOFT_CLIENT_ID', 'MICROSOFT_CLIENT_SECRET'],
        },
      ],
      accounts: [],
    });

    render(
      <MemoryRouter>
        <EmailIntegrationSettings />
      </MemoryRouter>
    );

    expect(await screen.findAllByText(/Backend configuration required:/i)).toHaveLength(2);
    expect(screen.getByRole('button', { name: /Connect Gmail/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /Connect Outlook/i })).toBeDisabled();
  });

  it('skips Outlook warning cleanly when only Google Gmail is configured', async () => {
    vi.mocked(emailIntegrationsApi.list).mockResolvedValue({
      encryption_configured: true,
      providers: [
        { provider: 'gmail', configured: true, missing_env_vars: [] },
        {
          provider: 'outlook',
          configured: false,
          missing_env_vars: ['MICROSOFT_CLIENT_ID', 'MICROSOFT_CLIENT_SECRET'],
        },
      ],
      accounts: [],
    });

    render(
      <MemoryRouter>
        <EmailIntegrationSettings />
      </MemoryRouter>
    );

    expect(await screen.findByRole('button', { name: /Connect Gmail/i })).toBeEnabled();
    expect(screen.queryByRole('button', { name: /Connect Outlook/i })).not.toBeInTheDocument();
    expect(screen.getByText(/Microsoft Outlook integration is skipped/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Configure Outlook Later/i }));
    expect(screen.getByRole('button', { name: /Connect Outlook/i })).toBeDisabled();
  });
});

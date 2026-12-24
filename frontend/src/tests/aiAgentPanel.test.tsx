import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { AiAgentPanel } from '../components/ide/AiAgentPanel';
import { aiApi } from '../services/api';

vi.mock('../services/api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../services/api')>();
  return {
    ...actual,
    getAccessToken: () => null,
    aiApi: {
      status: vi.fn(),
      context: vi.fn(),
      chat: vi.fn(),
      plan: vi.fn(),
      generate: vi.fn(),
      continueTask: vi.fn(),
      stop: vi.fn(),
      pause: vi.fn(),
      resume: vi.fn(),
      revert: vi.fn(),
      approveProposal: vi.fn(),
      getTask: vi.fn(),
      usage: vi.fn(),
    },
  };
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe('AiAgentPanel', () => {
  it('shows unconfigured notice when GEMINI_API_KEY is missing', async () => {
    vi.mocked(aiApi.status).mockResolvedValue({
      configured: false,
      model: 'gemini-2.5-flash',
      timeout_seconds: 90,
      control_modes: ['autonomous', 'interactive'],
      target_modes: ['cloud', 'local'],
    });
    vi.mocked(aiApi.context).mockResolvedValue({
      project_id: 'proj-1',
      stage: 'idle',
      requirements: '',
      plan_markdown: '',
      implemented_files: [],
      conversation: [],
      pending_proposals: [],
    });
    vi.mocked(aiApi.usage).mockResolvedValue({
      requests: 0,
      prompt_tokens: 0,
      candidates_tokens: 0,
      total_tokens: 0,
      model: 'gemini-2.5-flash',
    });

    render(<AiAgentPanel projectId="proj-1" canEdit={true} />);

    expect(await screen.findByText('Key Missing')).toBeTruthy();
    expect(screen.getByText(/GEMINI_API_KEY/i)).toBeTruthy();
  });

  it('runs autonomous build, displays generated files, and triggers file/preview callbacks', async () => {
    vi.mocked(aiApi.status).mockResolvedValue({
      configured: true,
      model: 'gemini-2.5-flash',
      timeout_seconds: 90,
      control_modes: ['autonomous', 'interactive'],
      target_modes: ['cloud', 'local'],
    });
    vi.mocked(aiApi.context).mockResolvedValue({
      project_id: 'proj-1',
      stage: 'idle',
      requirements: '',
      plan_markdown: '',
      implemented_files: [],
      conversation: [],
      pending_proposals: [],
    });
    vi.mocked(aiApi.usage).mockResolvedValue({
      requests: 1,
      prompt_tokens: 100,
      candidates_tokens: 50,
      total_tokens: 150,
      model: 'gemini-2.5-flash',
    });
    vi.mocked(aiApi.generate).mockResolvedValue({
      task_id: 'task-1',
      status: 'completed',
      stage: 'completed',
      summary: 'Built src/app.py successfully.',
      plan_markdown: '## Requirements Analysis\nBuild app.py',
      changed_files: ['src/app.py'],
      implemented_files: ['src/app.py'],
      pending_proposals: [],
    });

    const onFilesUpdated = vi.fn();
    const onOpenFilePath = vi.fn();
    const onOpenPreview = vi.fn();

    render(
      <AiAgentPanel
        projectId="proj-1"
        canEdit={true}
        onFilesUpdated={onFilesUpdated}
        onOpenFilePath={onOpenFilePath}
        onOpenPreview={onOpenPreview}
      />
    );

    await screen.findByText('gemini-2.5-flash');
    const textarea = screen.getByPlaceholderText(/Describe the app or feature/i);
    fireEvent.change(textarea, { target: { value: 'Build a Flask app' } });
    fireEvent.click(screen.getByRole('button', { name: /Build App/i }));

    await waitFor(() => {
      expect(aiApi.generate).toHaveBeenCalledWith(
        expect.objectContaining({
          project_id: 'proj-1',
          prompt: 'Build a Flask app',
          control_mode: 'autonomous',
          target_mode: 'cloud',
        })
      );
    });

    const fileBtn = await screen.findByRole('button', { name: /src\/app\.py/i });
    fireEvent.click(fileBtn);
    expect(onOpenFilePath).toHaveBeenCalledWith('src/app.py');

    const previewBtn = screen.getByRole('button', { name: /Web Preview/i });
    fireEvent.click(previewBtn);
    expect(onOpenPreview).toHaveBeenCalled();
    expect(onFilesUpdated).toHaveBeenCalled();
  });

  it('supports interactive proposal approval and read-only enforcement', async () => {
    vi.mocked(aiApi.status).mockResolvedValue({
      configured: true,
      model: 'gemini-2.5-flash',
      timeout_seconds: 90,
      control_modes: ['autonomous', 'interactive'],
      target_modes: ['cloud', 'local'],
    });
    vi.mocked(aiApi.context).mockResolvedValue({
      project_id: 'proj-1',
      stage: 'awaiting_approval',
      requirements: 'Create config.json',
      plan_markdown: '',
      implemented_files: [],
      conversation: [],
      pending_proposals: [
        {
          proposal_id: 'prop-123',
          action: 'create_file',
          path: 'config.json',
          summary: 'Add config file',
          status: 'pending',
        },
      ],
    });
    vi.mocked(aiApi.usage).mockResolvedValue({
      requests: 1,
      prompt_tokens: 10,
      candidates_tokens: 10,
      total_tokens: 20,
      model: 'gemini-2.5-flash',
    });
    vi.mocked(aiApi.approveProposal).mockResolvedValue({ status: 'created', path: 'config.json' });

    const { rerender } = render(<AiAgentPanel projectId="proj-1" canEdit={true} />);

    const approveBtn = await screen.findByRole('button', { name: /Approve/i });
    fireEvent.click(approveBtn);

    await waitFor(() => {
      expect(aiApi.approveProposal).toHaveBeenCalledWith('proj-1', 'prop-123', 'approve');
    });

    rerender(<AiAgentPanel projectId="proj-1" canEdit={false} />);
    const textarea = screen.getByPlaceholderText(/Read-only access/i) as HTMLTextAreaElement;
    expect(textarea.disabled).toBe(true);
  });

  it('supports switching to read-only Chat Mode and sending a question', async () => {
    vi.mocked(aiApi.status).mockResolvedValue({
      configured: true,
      model: 'gemini-2.5-flash',
      timeout_seconds: 90,
      control_modes: ['autonomous', 'interactive'],
      target_modes: ['cloud', 'local'],
    });
    vi.mocked(aiApi.context).mockResolvedValue({
      project_id: 'proj-1',
      stage: 'idle',
      requirements: '',
      plan_markdown: '',
      implemented_files: [],
      conversation: [],
      pending_proposals: [],
    });
    vi.mocked(aiApi.usage).mockResolvedValue({
      requests: 0,
      prompt_tokens: 0,
      candidates_tokens: 0,
      total_tokens: 0,
      model: 'gemini-2.5-flash',
    });
    vi.mocked(aiApi.chat).mockResolvedValue({
      mode: 'chat',
      answer: 'This component renders the main dashboard.',
      usage: { total_tokens: 12 },
      referenced_files: ['src/App.tsx'],
    });

    render(<AiAgentPanel projectId="proj-1" canEdit={false} activeFilePath="src/App.tsx" />);
    await screen.findByText('gemini-2.5-flash');

    fireEvent.click(screen.getByRole('button', { name: /Chat Mode/i }));
    const textarea = screen.getByPlaceholderText(/Ask a coding question/i) as HTMLTextAreaElement;
    expect(textarea.disabled).toBe(false);
    fireEvent.change(textarea, { target: { value: 'Explain App.tsx' } });
    fireEvent.click(screen.getByRole('button', { name: /Ask Chat/i }));

    await waitFor(() => {
      expect(aiApi.chat).toHaveBeenCalledWith({
        project_id: 'proj-1',
        prompt: 'Explain App.tsx',
        attached_files: ['src/App.tsx'],
      });
    });
    expect(await screen.findByText(/This component renders the main dashboard/i)).toBeTruthy();
  });
});

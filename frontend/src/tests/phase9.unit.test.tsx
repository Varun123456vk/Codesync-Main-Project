import { describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import * as Y from 'yjs';
import { CodeChangeBanner } from '../components/ide/CodeChangeBanner';
import { VariablesPanel } from '../components/ide/VariablesPanel';
import { CallStackPanel } from '../components/ide/CallStackPanel';
import type { CdpCallFrame, CdpVariableNode } from '../types';

describe('CodeSync Phase 9 Frontend Unit Suite', () => {
  it('T1/T3: converges concurrent & offline-reconnected Yjs document edits without data loss', () => {
    const docA = new Y.Doc();
    const docB = new Y.Doc();
    const txtA = docA.getText('monaco');
    const txtB = docB.getText('monaco');

    txtA.insert(0, 'function sum(a, b) { return a + b; }\n');
    Y.applyUpdate(docB, Y.encodeStateAsUpdate(docA));
    expect(txtB.toString()).toBe(txtA.toString());

    // Simulate offline concurrent edits on the same file by User A and User B
    docA.transact(() => {
      txtA.insert(txtA.length, '// edited by A\n');
    });
    docB.transact(() => {
      txtB.insert(0, '// header by B\n');
    });

    // Reconnect and exchange state updates
    const updateFromA = Y.encodeStateAsUpdate(docA, Y.encodeStateVector(docB));
    const updateFromB = Y.encodeStateAsUpdate(docB, Y.encodeStateVector(docA));
    Y.applyUpdate(docB, updateFromA);
    Y.applyUpdate(docA, updateFromB);

    expect(txtA.toString()).toBe(txtB.toString());
    expect(txtA.toString()).toContain('// header by B');
    expect(txtA.toString()).toContain('// edited by A');
  });

  it('T7/T8: renders CodeChangeBanner with Stale pill, metadata, and non-blocking callbacks', () => {
    const onRestart = vi.fn();
    const onRefresh = vi.fn();
    const onDismiss = vi.fn();

    render(
      <CodeChangeBanner
        filePath="src/app.js"
        modifiedBy="Developer B"
        changedLineRange={{ start_line: 4, end_line: 7 }}
        onRestartDebugging={onRestart}
        onRefreshView={onRefresh}
        onDismiss={onDismiss}
      />
    );

    expect(
      screen.getByText(/Code changed since this debug session started/i)
    ).toBeTruthy();
    expect(screen.getByText(/Stale/i)).toBeTruthy();
    expect(screen.getByText(/app\.js · Lines 4–7/i)).toBeTruthy();
    expect(screen.getByText(/Developer B/i)).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: /Refresh View/i }));
    expect(onRefresh).toHaveBeenCalledTimes(1);
    expect(onRestart).toHaveBeenCalledTimes(0);

    fireEvent.click(screen.getByRole('button', { name: /Dismiss/i }));
    expect(onDismiss).toHaveBeenCalledTimes(1);
    expect(onRestart).toHaveBeenCalledTimes(0);

    fireEvent.click(screen.getByRole('button', { name: /Restart Debugging/i }));
    expect(onRestart).toHaveBeenCalledTimes(1);
    cleanup();
  });

  it('T6: expands nested variables and gates call stack selection for non-owners', () => {
    const vars: CdpVariableNode[] = [
      { name: 'total', value: '120', type: 'number', expandable: false, children: [] },
      {
        name: 'summary',
        value: '{count: 3}',
        type: 'object',
        expandable: true,
        children: [
          { name: 'count', value: '3', type: 'number', expandable: false, children: [] },
        ],
      },
    ];
    render(<VariablesPanel variables={vars} status="paused" />);
    expect(screen.getByText('total')).toBeTruthy();
    expect(screen.getByText('120')).toBeTruthy();

    // Expand nested summary object
    fireEvent.click(screen.getByText('summary'));
    expect(screen.getByText('count')).toBeTruthy();
    cleanup();

    const frames: CdpCallFrame[] = [
      { frame_id: 'f0', function_name: 'calculateScore', file_path: 'src/app.js', line: 5, column: 4 },
      { frame_id: 'f1', function_name: '(module)', file_path: 'src/app.js', line: 12, column: 1 },
    ];
    const onSelect = vi.fn();
    render(
      <CallStackPanel
        frames={frames}
        selectedFrameId="f0"
        canControl={false}
        status="paused"
        onSelectFrame={onSelect}
      />
    );
    const callerBtn = screen.getByRole('button', { name: /\(module\)/i });
    expect((callerBtn as HTMLButtonElement).disabled).toBe(true);
    cleanup();
  });
});

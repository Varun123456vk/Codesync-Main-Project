import React, { useEffect, useRef } from 'react';
import Editor, { type OnMount } from '@monaco-editor/react';
import * as Y from 'yjs';
import { WebsocketProvider } from 'y-websocket';
import { MonacoBinding } from 'y-monaco';
import { WS_BASE_URL, getAccessToken } from '../../services/api';

interface EditorDiagnosticMarker {
  line: number;
  column?: number;
  message: string;
  severity?: 'error' | 'warning' | string;
}

interface CollaborativeCodeEditorProps {
  projectId: string;
  fileId: string;
  initialContent: string;
  language: string;
  userName: string;
  userColor?: string;
  themeMode?: 'terra-dark' | 'terra-light';
  readOnly?: boolean;
  enableYjs?: boolean;
  breakpoints?: number[];
  activeLine?: number | null;
  jumpToLine?: { fileId: string; line: number; column?: number; nonce: number } | null;
  markers?: EditorDiagnosticMarker[];
  onToggleBreakpoint?: (line: number) => void;
  onContentChange?: (content: string) => void;
  onCursorChange?: (line: number, column: number) => void;
  onSyncStatusChange?: (status: 'connected' | 'connecting' | 'disconnected') => void;
}

export const CollaborativeCodeEditor: React.FC<CollaborativeCodeEditorProps> = ({
  projectId,
  fileId,
  initialContent,
  language,
  userName,
  userColor = '#3B82F6',
  themeMode = 'terra-dark',
  readOnly = false,
  enableYjs = true,
  breakpoints = [],
  activeLine = null,
  jumpToLine = null,
  markers = [],
  onToggleBreakpoint,
  onContentChange,
  onCursorChange,
  onSyncStatusChange,
}) => {
  const editorRef = useRef<any>(null);
  const monacoRef = useRef<any>(null);
  const bindingRef = useRef<MonacoBinding | null>(null);
  const providerRef = useRef<WebsocketProvider | null>(null);
  const ydocRef = useRef<Y.Doc | null>(null);
  const decorationsRef = useRef<string[]>([]);
  const onToggleBreakpointRef = useRef(onToggleBreakpoint);

  useEffect(() => {
    onToggleBreakpointRef.current = onToggleBreakpoint;
  }, [onToggleBreakpoint]);

  const applyDecorations = () => {
    const editor = editorRef.current;
    const monaco = monacoRef.current;
    if (!editor || !monaco) return;

    const decs: any[] = [];
    for (const bp of breakpoints) {
      decs.push({
        range: new monaco.Range(bp, 1, bp, 1),
        options: {
          isWholeLine: false,
          glyphMarginClassName: 'codesync-breakpoint-glyph',
          glyphMarginHoverMessage: { value: `Breakpoint at line ${bp}` },
        },
      });
    }
    if (activeLine && activeLine > 0) {
      decs.push({
        range: new monaco.Range(activeLine, 1, activeLine, 1),
        options: {
          isWholeLine: true,
          className:
            themeMode === 'terra-dark'
              ? 'codesync-active-line-dark'
              : 'codesync-active-line-light',
          glyphMarginClassName: 'codesync-active-arrow-glyph',
        },
      });
    }
    decorationsRef.current = editor.deltaDecorations(decorationsRef.current, decs);
  };

  useEffect(() => {
    applyDecorations();
  }, [breakpoints, activeLine, themeMode]);

  useEffect(() => {
    if (!jumpToLine || jumpToLine.fileId !== fileId) return;
    const editor = editorRef.current;
    if (!editor) return;
    const ln = Math.max(1, jumpToLine.line || 1);
    const col = Math.max(1, jumpToLine.column || 1);
    editor.revealLineInCenter(ln);
    editor.setPosition({ lineNumber: ln, column: col });
    editor.focus();
  }, [jumpToLine, fileId]);

  useEffect(() => {
    const editor = editorRef.current;
    const monaco = monacoRef.current;
    if (!editor || !monaco) return;
    const model = editor.getModel();
    if (!model) return;
    const mapped = markers.map((m) => ({
      startLineNumber: Math.max(1, m.line),
      startColumn: Math.max(1, m.column || 1),
      endLineNumber: Math.max(1, m.line),
      endColumn: Math.max(2, (m.column || 1) + 20),
      message: m.message,
      severity:
        m.severity === 'warning'
          ? monaco.MarkerSeverity.Warning
          : monaco.MarkerSeverity.Error,
    }));
    monaco.editor.setModelMarkers(model, 'codesync-diagnostics', mapped);
  }, [markers, fileId]);

  useEffect(() => {
    // Cleanup previous Yjs binding on file switch or unmount
    return () => {
      bindingRef.current?.destroy();
      bindingRef.current = null;
      providerRef.current?.destroy();
      providerRef.current = null;
      ydocRef.current?.destroy();
      ydocRef.current = null;
    };
  }, [projectId, fileId, enableYjs]);

  const handleMount: OnMount = (editor, monaco) => {
    editorRef.current = editor;
    monacoRef.current = monaco;

    // Define Terra Dark Green-Black & Terra Light themes
    monaco.editor.defineTheme('codesync-terra-dark', {
      base: 'vs-dark',
      inherit: true,
      rules: [
        { token: 'comment', foreground: '6F8578', fontStyle: 'italic' },
        { token: 'keyword', foreground: '8CC9A2' },
        { token: 'string', foreground: 'D8B579' },
        { token: 'number', foreground: 'E2986A' },
        { token: 'identifier', foreground: 'E4EBE6' },
      ],
      colors: {
        'editor.background': '#111714',
        'editor.foreground': '#E4EBE6',
        'editorLineNumber.foreground': '#4E6155',
        'editorLineNumber.activeForeground': '#A4C3AE',
        'editor.lineHighlightBackground': '#1A241E',
        'editor.selectionBackground': '#2B4C38',
        'editorCursor.foreground': '#78A886',
        'editorGutter.background': '#111714',
      },
    });

    monaco.editor.defineTheme('codesync-terra-light', {
      base: 'vs',
      inherit: true,
      rules: [
        { token: 'comment', foreground: '8E9087', fontStyle: 'italic' },
        { token: 'keyword', foreground: '356348' },
        { token: 'string', foreground: '9E6C24' },
        { token: 'number', foreground: 'B54842' },
      ],
      colors: {
        'editor.background': '#FFFFFF',
        'editor.foreground': '#242821',
        'editorLineNumber.foreground': '#9A9C94',
        'editorLineNumber.activeForeground': '#242821',
        'editor.lineHighlightBackground': '#FAF6F0',
        'editor.selectionBackground': '#CBEAD2',
        'editorGutter.background': '#FFFFFF',
      },
    });

    monaco.editor.setTheme(
      themeMode === 'terra-dark' ? 'codesync-terra-dark' : 'codesync-terra-light'
    );

    const model = editor.getModel();
    if (model && model.getValue() !== initialContent && !enableYjs) {
      model.setValue(initialContent);
    }

    editor.onDidChangeCursorPosition((e) => {
      onCursorChange?.(e.position.lineNumber, e.position.column);
    });

    editor.onMouseDown((e) => {
      if (
        onToggleBreakpointRef.current &&
        (e.target.type === monaco.editor.MouseTargetType.GUTTER_GLYPH_MARGIN ||
          e.target.type === monaco.editor.MouseTargetType.GUTTER_LINE_NUMBERS)
      ) {
        const line = e.target.position?.lineNumber;
        if (line) onToggleBreakpointRef.current(line);
      }
    });

    if (enableYjs && model) {
      let cancelled = false;
      let fallbackTimer: ReturnType<typeof setTimeout> | null = null;

      getAccessToken().then((token) => {
        if (cancelled) return;
        const ydoc = new Y.Doc();
        const ytext = ydoc.getText('monaco');
        const roomName = `${projectId}:${fileId}`;
        const provider = new WebsocketProvider(`${WS_BASE_URL}/ws/yjs`, roomName, ydoc, {
          params: token ? { token } : {},
        });

        onSyncStatusChange?.('connecting');
        provider.on('status', (evt: { status: 'connected' | 'connecting' | 'disconnected' }) => {
          onSyncStatusChange?.(evt.status);
        });

        provider.awareness.setLocalStateField('user', {
          name: userName,
          color: userColor,
          readOnly,
        });

        const seedIfEmpty = () => {
          if (readOnly || !initialContent) return;
          const states = Array.from(provider.awareness.getStates().values());
          const peerSeeded = states.some((st: any) => st?.seeded === true);
          if (ytext.length === 0 && !peerSeeded) {
            provider.awareness.setLocalStateField('seeded', true);
            ydoc.transact(() => {
              if (ytext.length === 0) {
                ytext.insert(0, initialContent);
              }
            });
          }
        };

        provider.once('sync', (isSynced: boolean) => {
          if (isSynced) seedIfEmpty();
        });

        // Fallback seed if server hasn't received peer sync within 450ms
        fallbackTimer = setTimeout(() => {
          if (!cancelled) seedIfEmpty();
        }, 450);

        const binding = new MonacoBinding(
          ytext,
          model,
          new Set([editor]),
          provider.awareness
        );

        ydocRef.current = ydoc;
        providerRef.current = provider;
        bindingRef.current = binding;

        ytext.observe(() => {
          onContentChange?.(ytext.toString());
        });
      });

      return () => {
        cancelled = true;
        if (fallbackTimer) clearTimeout(fallbackTimer);
      };
    } else if (model) {
      model.onDidChangeContent(() => {
        onContentChange?.(model.getValue());
      });
    }

    applyDecorations();
  };

  return (
    <div className="w-full h-full relative codesync-monaco-container">
      <style>{`
        .codesync-breakpoint-glyph {
          background: #C84C45;
          border-radius: 9999px;
          width: 10px !important;
          height: 10px !important;
          margin-left: 6px;
          margin-top: 5px;
        }
        .codesync-active-line-dark {
          background: rgba(74, 124, 89, 0.25);
          border-left: 3px solid #78A886;
        }
        .codesync-active-line-light {
          background: #EFEAE0;
          border-left: 3px solid #B58C49;
        }
        .codesync-active-arrow-glyph::after {
          content: "▶";
          color: #B58C49;
          font-size: 11px;
          margin-left: 5px;
        }
        .yRemoteSelection {
          background-color: rgba(59, 130, 246, 0.22);
        }
        .yRemoteSelectionHead {
          position: relative;
          border-left: 2px solid #3B82F6;
          border-top: 2px solid #3B82F6;
          height: 100%;
          box-sizing: border-box;
        }
      `}</style>
      <Editor
        key={`${projectId}:${fileId}:${themeMode}:${enableYjs}`}
        height="100%"
        language={language}
        defaultValue={initialContent}
        theme={themeMode === 'terra-dark' ? 'codesync-terra-dark' : 'codesync-terra-light'}
        onMount={handleMount}
        options={{
          fontSize: 13.5,
          lineHeight: 22,
          fontFamily: "'JetBrains Mono', 'Fira Code', Consolas, monospace",
          minimap: { enabled: false },
          scrollBeyondLastLine: false,
          smoothScrolling: true,
          glyphMargin: true,
          lineNumbers: 'on',
          automaticLayout: true,
          tabSize: 4,
          readOnly,
          padding: { top: 12, bottom: 12 },
          renderLineHighlight: 'all',
        }}
      />
    </div>
  );
};

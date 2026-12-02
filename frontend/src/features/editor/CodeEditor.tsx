import React from 'react';
import Editor, { type OnMount } from '@monaco-editor/react';

interface CodeEditorProps {
  content: string;
  language?: string;
  readOnly?: boolean;
  onChange?: (value: string | undefined) => void;
  onMount?: OnMount;
}

export const CodeEditor: React.FC<CodeEditorProps> = ({
  content,
  language = 'python',
  readOnly = false,
  onChange,
  onMount,
}) => {
  return (
    <div style={{ width: '100%', height: '100%', position: 'relative' }}>
      <Editor
        height="100%"
        language={language}
        value={content}
        theme="vs-dark"
        options={{
          fontSize: 14,
          fontFamily: "'JetBrains Mono', 'Fira Code', Consolas, monospace",
          minimap: { enabled: true },
          scrollBeyondLastLine: false,
          smoothScrolling: true,
          cursorBlinking: 'smooth',
          cursorSmoothCaretAnimation: 'on',
          readOnly: readOnly,
          renderLineHighlight: 'all',
          lineNumbers: 'on',
          automaticLayout: true,
          tabSize: 4,
          padding: { top: 12, bottom: 12 },
        }}
        onChange={onChange}
        onMount={onMount}
      />
    </div>
  );
};

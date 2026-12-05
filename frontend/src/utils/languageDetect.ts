/**
 * Client-side language detection for Monaco syntax highlighting and Run/Preview classification.
 * Actual execution capability is always verified against real backend or Local Agent runtime probes.
 */

export interface DetectedFileLanguage {
  language: string;
  monacoLanguage: string;
  executable: boolean;
  previewable: boolean;
  reason?: string;
}

const DOC_EXTS = ['.md', '.markdown', '.mdx', '.txt', '.rst'];
const NON_EXEC_EXTS = [
  '.json',
  '.yml',
  '.yaml',
  '.toml',
  '.xml',
  '.svg',
  '.png',
  '.jpg',
  '.jpeg',
  '.gif',
  '.webp',
  '.ico',
  '.pdf',
  '.lock',
];

export function detectFileLanguage(filePath: string): DetectedFileLanguage {
  const clean = (filePath || '').trim();
  const lower = clean.toLowerCase();

  if (DOC_EXTS.some((ext) => lower.endsWith(ext))) {
    return {
      language: lower.endsWith('.txt') ? 'plaintext' : 'markdown',
      monacoLanguage: lower.endsWith('.txt') ? 'plaintext' : 'markdown',
      executable: false,
      previewable: false,
      reason: 'This file is documentation and cannot be executed.',
    };
  }

  if (NON_EXEC_EXTS.some((ext) => lower.endsWith(ext))) {
    const monaco =
      lower.endsWith('.json')
        ? 'json'
        : lower.endsWith('.yml') || lower.endsWith('.yaml')
        ? 'yaml'
        : lower.endsWith('.xml') || lower.endsWith('.svg')
        ? 'xml'
        : 'plaintext';
    return {
      language: monaco,
      monacoLanguage: monaco,
      executable: false,
      previewable: false,
      reason: `Cannot execute "${clean.split('/').pop() || clean}": not an executable source file.`,
    };
  }

  if (lower.endsWith('.py')) return { language: 'python', monacoLanguage: 'python', executable: true, previewable: false };
  if (lower.endsWith('.java')) return { language: 'java', monacoLanguage: 'java', executable: true, previewable: false };
  if (lower.endsWith('.c')) return { language: 'c', monacoLanguage: 'c', executable: true, previewable: false };
  if (lower.endsWith('.cpp') || lower.endsWith('.cc') || lower.endsWith('.cxx') || lower.endsWith('.hpp')) {
    return { language: 'cpp', monacoLanguage: 'cpp', executable: true, previewable: false };
  }
  if (lower.endsWith('.js') || lower.endsWith('.mjs') || lower.endsWith('.cjs')) {
    return { language: 'javascript', monacoLanguage: 'javascript', executable: true, previewable: false };
  }
  if (lower.endsWith('.ts')) return { language: 'typescript', monacoLanguage: 'typescript', executable: true, previewable: false };
  if (lower.endsWith('.jsx') || lower.endsWith('.tsx')) {
    return { language: 'react', monacoLanguage: 'typescript', executable: false, previewable: true };
  }
  if (lower.endsWith('.html') || lower.endsWith('.htm')) {
    return { language: 'html', monacoLanguage: 'html', executable: false, previewable: true };
  }
  if (lower.endsWith('.css') || lower.endsWith('.scss')) {
    return { language: 'css', monacoLanguage: 'css', executable: false, previewable: true };
  }
  if (lower.endsWith('.php')) return { language: 'php', monacoLanguage: 'php', executable: true, previewable: false };
  if (lower.endsWith('.go')) return { language: 'go', monacoLanguage: 'go', executable: true, previewable: false };
  if (lower.endsWith('.cs')) return { language: 'csharp', monacoLanguage: 'csharp', executable: true, previewable: false };
  if (lower.endsWith('.sql')) return { language: 'sql', monacoLanguage: 'sql', executable: true, previewable: false };
  if (lower.endsWith('.sh') || lower.endsWith('.bash')) {
    return { language: 'bash', monacoLanguage: 'shell', executable: true, previewable: false };
  }

  return {
    language: 'plaintext',
    monacoLanguage: 'plaintext',
    executable: false,
    previewable: false,
    reason: `Unsupported file type for "${clean.split('/').pop() || clean}".`,
  };
}

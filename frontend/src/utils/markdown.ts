export interface MdBlock {
  type: 'text' | 'code';
  lang?: string;
  content?: string;
  html?: string;
}

function escapeHtml(s: string): string {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function renderTextBlock(text: string): string {
  return text
    .split('\n')
    .map((raw) => {
      const line = escapeHtml(raw);
      if (/^#{1,4}\s+/.test(raw)) return `<div class="md-h">${line.replace(/^#{1,4}\s+/, '')}</div>`;
      if (/^\s*[-*]\s+/.test(raw)) return `<div class="md-li">• ${line.replace(/^\s*[-*]\s+/, '')}</div>`;
      return line
        .replace(/`([^`\n]+)`/g, '<code>$1</code>')
        .replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')
        .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
    })
    .join('<br>');
}

/** 把模型输出的简单 markdown 切成 文本块 / 代码块（支持流式未闭合的 ``` 代码块）。 */
export function parseMarkdownBlocks(src: string): MdBlock[] {
  const blocks: MdBlock[] = [];
  const re = /```([\w+-]*)\n([\s\S]*?)```/g;
  let last = 0;
  let m: RegExpExecArray | null;
  while ((m = re.exec(src))) {
    if (m.index > last) {
      const t = src.slice(last, m.index);
      if (t.trim()) blocks.push({ type: 'text', html: renderTextBlock(t.trim()) });
    }
    blocks.push({ type: 'code', lang: m[1] || '', content: m[2].replace(/\n$/, '') });
    last = m.index + m[0].length;
  }
  const rest = src.slice(last);
  const open = rest.indexOf('```');
  if (open >= 0) {
    const before = rest.slice(0, open);
    if (before.trim()) blocks.push({ type: 'text', html: renderTextBlock(before.trim()) });
    const after = rest.slice(open + 3);
    const nl = after.indexOf('\n');
    const lang = nl >= 0 ? after.slice(0, nl).trim() : '';
    const code = nl >= 0 ? after.slice(nl + 1) : '';
    blocks.push({ type: 'code', lang, content: code });
  } else if (rest.trim()) {
    blocks.push({ type: 'text', html: renderTextBlock(rest.trim()) });
  }
  return blocks;
}

/** 去掉 markdown 代码围栏，尽量只留下可执行命令（用于另存为模板）。 */
export function stripCodeFences(src: string): string {
  const blocks: string[] = [];
  const re = /```[\w+-]*\n([\s\S]*?)```/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(src))) blocks.push(m[1].replace(/\n$/, ''));
  if (blocks.length) return blocks.join('\n');
  return src.replace(/^```[\w+-]*\n?/, '').replace(/\n?```\s*$/, '');
}

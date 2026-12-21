export interface MdBlock {
  type: 'text' | 'code';
  lang?: string;
  content?: string;
  html?: string;
}

function escapeHtml(s: string): string {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function renderInline(raw: string): string {
  let text = escapeHtml(raw);
  const codes: string[] = [];
  text = text.replace(/`([^`\n]+)`/g, (_m, code) => {
    codes.push(`<code>${code}</code>`);
    return `\u0000${codes.length - 1}\u0000`;
  });
  text = text
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
    .replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[\s(])((?:https?:\/\/)[^\s<)]+)/g, '$1<a href="$2" target="_blank" rel="noopener">$2</a>');
  return text.replace(/\u0000(\d+)\u0000/g, (_m, idx) => codes[Number(idx)] || '');
}

function isTableSeparator(line: string): boolean {
  return /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(line) && line.includes('-');
}

function splitTableRow(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/, '')
    .replace(/\|$/, '')
    .split('|')
    .map((c) => c.trim());
}

const RE_HEADING = /^(#{1,6})\s+(.*)$/;
const RE_HR = /^\s*(-{3,}|\*{3,}|_{3,})\s*$/;
const RE_QUOTE = /^\s*>\s?/;
const RE_UL = /^\s*[-*+]\s+/;
const RE_OL = /^\s*\d+[.)]\s+/;

/** 简单但够用的 GFM 子集渲染：标题、列表、表格、引用、分割线、加粗、行内代码、链接。先转义 HTML 防注入。 */
function renderTextBlock(text: string): string {
  const lines = text.replace(/\r\n/g, '\n').split('\n');
  const out: string[] = [];
  const n = lines.length;
  let i = 0;

  const startsTable = (idx: number) => idx + 1 < n && lines[idx].includes('|') && isTableSeparator(lines[idx + 1]);

  while (i < n) {
    const line = lines[i];
    if (!line.trim()) {
      i++;
      continue;
    }
    const hm = line.match(RE_HEADING);
    if (hm) {
      const level = Math.min(hm[1].length, 4);
      out.push(`<div class="md-h md-h${level}">${renderInline(hm[2])}</div>`);
      i++;
      continue;
    }
    if (RE_HR.test(line)) {
      out.push('<hr class="md-hr">');
      i++;
      continue;
    }
    if (RE_QUOTE.test(line)) {
      const buf: string[] = [];
      while (i < n && RE_QUOTE.test(lines[i])) {
        buf.push(lines[i].replace(RE_QUOTE, ''));
        i++;
      }
      out.push(`<blockquote class="md-quote">${buf.map(renderInline).join('<br>')}</blockquote>`);
      continue;
    }
    if (startsTable(i)) {
      const header = splitTableRow(line);
      i += 2;
      const rows: string[][] = [];
      while (i < n && lines[i].trim() && lines[i].includes('|')) {
        rows.push(splitTableRow(lines[i]));
        i++;
      }
      let html = '<div class="md-table-wrap"><table class="md-table"><thead><tr>';
      html += header.map((c) => `<th>${renderInline(c)}</th>`).join('');
      html += '</tr></thead><tbody>';
      for (const r of rows) {
        html += '<tr>' + header.map((_, idx) => `<td>${renderInline(r[idx] ?? '')}</td>`).join('') + '</tr>';
      }
      html += '</tbody></table></div>';
      out.push(html);
      continue;
    }
    if (RE_UL.test(line)) {
      const items: string[] = [];
      while (i < n && RE_UL.test(lines[i])) {
        items.push(lines[i].replace(RE_UL, ''));
        i++;
      }
      out.push('<ul class="md-ul">' + items.map((it) => `<li>${renderInline(it)}</li>`).join('') + '</ul>');
      continue;
    }
    if (RE_OL.test(line)) {
      const items: string[] = [];
      while (i < n && RE_OL.test(lines[i])) {
        items.push(lines[i].replace(RE_OL, ''));
        i++;
      }
      out.push('<ol class="md-ol">' + items.map((it) => `<li>${renderInline(it)}</li>`).join('') + '</ol>');
      continue;
    }
    // paragraph
    const para: string[] = [];
    while (i < n) {
      const cur = lines[i];
      if (!cur.trim()) break;
      if (RE_HEADING.test(cur) || RE_HR.test(cur) || RE_QUOTE.test(cur) || RE_UL.test(cur) || RE_OL.test(cur)) break;
      if (startsTable(i)) break;
      para.push(cur);
      i++;
    }
    if (para.length) out.push(`<div class="md-p">${para.map(renderInline).join('<br>')}</div>`);
  }
  return out.join('');
}

/** 把模型输出的 markdown 切成 文本块 / 代码块（支持流式未闭合的 ``` 代码块）。 */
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

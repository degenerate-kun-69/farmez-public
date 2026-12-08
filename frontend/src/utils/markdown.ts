function escapeHtml(s: string): string {
  if (!s) return '';
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function inlineFormat(s: string): string {
  if (!s) return '';
  s = s.replace(/`([^`]+)`/g, '<code>$1</code>');
  s = s.replace(/\*\*\*(.+?)\*\*\*/g, '<strong><em>$1</em></strong>');
  s = s.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
  s = s.replace(/__(.+?)__/g, '<strong>$1</strong>');
  s = s.replace(/(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)/g, '<em>$1</em>');
  s = s.replace(/(?<!_)_(?!_)(.+?)(?<!_)_(?!_)/g, '<em>$1</em>');
  s = s.replace(
    /(https?:\/\/[^\s<>"]+)/g,
    '<a href="$1" target="_blank" rel="noopener noreferrer">$1</a>'
  );
  return s;
}

function renderTable(tableLines: string[]): string {
  const parseRow = (line: string) =>
    line.trim().replace(/^\||\|$/g, '').split('|').map(c => c.trim());

  const sepIdx = tableLines.findIndex(l => /^\s*\|[\s\-:|]+\|\s*$/.test(l));
  let html = '<table>';

  if (sepIdx > 0) {
    html += '<thead>';
    for (let i = 0; i < sepIdx; i++) {
      html +=
        '<tr>' +
        parseRow(tableLines[i])
          .map(c => `<th>${inlineFormat(escapeHtml(c))}</th>`)
          .join('') +
        '</tr>';
    }
    html += '</thead><tbody>';
    for (let i = sepIdx + 1; i < tableLines.length; i++) {
      html +=
        '<tr>' +
        parseRow(tableLines[i])
          .map(c => `<td>${inlineFormat(escapeHtml(c))}</td>`)
          .join('') +
        '</tr>';
    }
    html += '</tbody>';
  } else {
    html += '<tbody>';
    tableLines.forEach(l => {
      html +=
        '<tr>' +
        parseRow(l)
          .map(c => `<td>${inlineFormat(escapeHtml(c))}</td>`)
          .join('') +
        '</tr>';
    });
    html += '</tbody>';
  }

  return html + '</table>';
}

export function renderMarkdown(text: string): string {
  if (!text) return '';

  let src = String(text)
    .replace(/\\r\\n|\\r/g, '\n')
    .replace(/\\n/g, '\n')
    .replace(/\\t/g, '\t')
    .replace(/\\\\/g, '\\')
    .replace(/\r\n|\r/g, '\n');

  const codeBlocks: string[] = [];
  src = src.replace(/```([^\n]*)\n([\s\S]*?)```/g, (_, lang: string, code: string) => {
    const idx = codeBlocks.length;
    const langAttr = lang.trim()
      ? ` class="language-${escapeHtml(lang.trim())}"`
      : '';
    codeBlocks.push(`<pre><code${langAttr}>${escapeHtml(code.trimEnd())}</code></pre>`);
    return `@@FARMEZ_CODE_${idx}@@`;
  });

  const lines = src.split('\n');
  const output: string[] = [];
  let inUl = false;
  let inOl = false;

  const flushLists = () => {
    if (inUl) {
      output.push('</ul>');
      inUl = false;
    }
    if (inOl) {
      output.push('</ol>');
      inOl = false;
    }
  };

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i].trimEnd();

    if (/^@@FARMEZ_CODE_\d+@@$/.test(line.trim())) {
      flushLists();
      output.push(line.trim());
      continue;
    }

    if (i + 1 < lines.length && /^=+\s*$/.test(lines[i + 1]) && line.trim()) {
      flushLists();
      output.push(`<h1>${inlineFormat(escapeHtml(line))}</h1>`);
      i++;
      continue;
    }

    if (i + 1 < lines.length && /^-+\s*$/.test(lines[i + 1]) && line.trim()) {
      flushLists();
      output.push(`<h2>${inlineFormat(escapeHtml(line))}</h2>`);
      i++;
      continue;
    }

    const hMatch = line.match(/^(#{1,6})\s+(.*)/);
    if (hMatch) {
      flushLists();
      const lvl = hMatch[1].length;
      output.push(`<h${lvl}>${inlineFormat(escapeHtml(hMatch[2].trimEnd()))}</h${lvl}>`);
      continue;
    }

    if (/^(\s*[-*_]){3,}\s*$/.test(line)) {
      flushLists();
      output.push('<hr>');
      continue;
    }

    const ulMatch = line.match(/^(\s*)[-*+•✓]\s+(.*)/);
    if (ulMatch) {
      if (!inUl) {
        if (inOl) {
          output.push('</ol>');
          inOl = false;
        }
        output.push('<ul>');
        inUl = true;
      }
      output.push(`<li>${inlineFormat(escapeHtml(ulMatch[2]))}</li>`);
      continue;
    }

    const olMatch = line.match(/^(\s*)\d+[.)]\s+(.*)/);
    if (olMatch) {
      if (!inOl) {
        if (inUl) {
          output.push('</ul>');
          inUl = false;
        }
        output.push('<ol>');
        inOl = true;
      }
      output.push(`<li>${inlineFormat(escapeHtml(olMatch[2]))}</li>`);
      continue;
    }

    if (/^\s*\|/.test(line)) {
      flushLists();
      const tableLines = [line];
      while (i + 1 < lines.length && /^\s*\|/.test(lines[i + 1])) {
        i++;
        tableLines.push(lines[i]);
      }
      output.push(renderTable(tableLines));
      continue;
    }

    if (line.trim() === '') {
      flushLists();
      output.push('');
      continue;
    }

    flushLists();
    output.push(`<p>${inlineFormat(escapeHtml(line))}</p>`);
  }

  flushLists();

  let html = output.join('\n').replace(/(\n\s*){3,}/g, '\n\n');
  html = html.replace(/@@FARMEZ_CODE_(\d+)@@/g, (_, idx: string) => codeBlocks[Number(idx)] || '');
  return html;
}

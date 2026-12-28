// Shows the archive. Each data file is a script that calls INDEX, CHAT or WORDS,
// because a page opened by double-click may load scripts but not JSON files.
const $ = id => document.getElementById(id);
const ICONS = {
  search: '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/>', menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
  list: '<path d="M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01"/>', copy: '<rect x="8.5" y="8.5" width="11" height="11" rx="2"/><path d="M15.5 8.5v-2a2 2 0 0 0-2-2h-7a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h2"/>',
  chev: '<path d="m9 6 6 6-6 6"/>', down: '<path d="M12 5v14m-6-6 6 6 6-6"/>', theme: '<circle cx="12" cy="12" r="8"/><path d="M12 4v16a8 8 0 0 0 0-16z" fill="currentColor"/>',
};
const icon = n => `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[n]}</svg>`;
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
document.querySelectorAll('[data-i]').forEach(e => e.innerHTML = icon(e.dataset.i));
$('menu').innerHTML = icon('menu'); $('down').innerHTML = icon('down'); $('theme').innerHTML = icon('theme');

let all = [], root = '', app = '', current = null, items = [], words = null, waitWords = null, jump = null, timer;
const store = { get: k => { try { return localStorage.getItem(k); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* private window */ } } };

function load(src, failed) {
  const s = document.createElement('script');
  s.src = src; s.onload = () => s.remove(); s.onerror = () => { s.remove(); failed && failed(); };
  document.head.append(s);
}

// ---------- markdown: escape first, then add our own tags
function inline(s) {
  const keep = [];
  const hold = h => `\u0001${keep.push(h) - 1}\u0002`;
  s = esc(s.replace(/[\u0001\u0002]/g, '')).replace(/(`+)(.+?)\1/g, (_, t, c) => hold(`<code>${c.trim()}</code>`))
    .replace(/!?\[([^\]]*)\]\((?:&lt;)?((?:[^()\s\u0001\u0002]|\([^()\u0001\u0002]*\))+?)(?:&gt;)?(?:\s+&quot;.*?&quot;)?\)/g, (_, t, u) =>
      hold(/^https?:\/\//.test(u) ? `<a href="${u}" target="_blank" rel="noopener noreferrer">${t || u}</a>` : (t || u)))
    .replace(/(^|[\s(])(https?:\/\/[^\s<)\u0001\u0002]+[^\s<).,;:\u0001\u0002])/g, (_, a, u) => a + hold(`<a href="${u}" target="_blank" rel="noopener noreferrer">${u}</a>`))
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>').replace(/(^|[^\w*])\*([^*\s][^*]*?)\*(?![\w*])/g, '$1<em>$2</em>').replace(/~~(.+?)~~/g, '<s>$1</s>');
  for (let n = 0; n < 4 && s.includes('\u0001'); n++) s = s.replace(/\u0001(\d+)\u0002/g, (_, i) => keep[i]);
  return s;
}
const cells = l => l.trim().replace(/^\||\|$/g, '').split(/(?<!\\)\|/).map(c => c.trim().replace(/\\\|/g, '|'));
const BULLET = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/;
function md(text) {
  const L = text.replace(/\r/g, '').split('\n'), out = [];
  let i = 0;
  const pre = c => `<div class="pre"><pre tabindex="0"><code>${esc(c)}</code></pre><button data-copy>Copy</button></div>`;
  while (i < L.length) {
    const l = L[i]; let m;
    if (!l.trim()) { i++; continue; }
    if ((m = l.match(/^\s*(`{3,}|~{3,})/))) {
      const c = [], end = m[1]; i++;
      while (i < L.length && !(L[i].trim().startsWith(end) && !L[i].trim().replace(/[`~]/g, ''))) c.push(L[i++]);
      i++; out.push(pre(c.join('\n'))); continue;
    }
    if ((m = l.match(/^(#{1,6})\s+(.*)/))) { const h = Math.min(5, m[1].length + 2); out.push(`<h${h}>${inline(m[2])}</h${h}>`); i++; continue; }
    if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(l)) { out.push('<hr>'); i++; continue; }
    if (l.includes('|') && /^[\s|:-]*-[\s|:-]*$/.test(L[i + 1] || '') && L[i + 1].includes('|')) {
      const head = cells(l), rows = []; i += 2;
      while (i < L.length && L[i].includes('|') && L[i].trim()) rows.push(cells(L[i++]));
      out.push(`<div class="wrap" tabindex="0"><table><thead><tr>${head.map(c => `<th>${inline(c)}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr>${r.map(c => `<td>${inline(c)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`);
      continue;
    }
    if (/^\s*>/.test(l)) { const q = []; while (i < L.length && /^\s*>/.test(L[i])) q.push(L[i++].replace(/^\s*>\s?/, '')); out.push(`<blockquote>${md(q.join('\n'))}</blockquote>`); continue; }
    if ((m = l.match(BULLET))) {
      const base = m[1].length, num = /\d/.test(m[2]), li = [];
      while (i < L.length) {
        const n = L[i].match(BULLET);
        if (n && n[1].length <= base + 1) { if (n[1].length < base || /\d/.test(n[2]) !== num) break; li.push([n[3]]); i++; }
        else if (li.length && (/^\s{2,}\S/.test(L[i]) || (!L[i].trim() && (/^\s{2,}\S/.test(L[i + 1] || '') || ((L[i + 1] || '').match(BULLET) || [])[1]?.length === base)))) { li.at(-1).push(L[i].replace(new RegExp(`^\\s{0,${base + 2}}`), '')); i++; }
        else break;
      }
      const tag = num ? 'ol' : 'ul';
      out.push(`<${tag}${num ? ` start="${parseInt(m[2])}"` : ''}>${li.map(x => { const rest = x.slice(1).join('\n'); return `<li>${inline(x[0])}${rest.trim() ? md(rest) : ''}</li>`; }).join('')}</${tag}>`);
      continue;
    }
    const p = [];
    do p.push(L[i++]); while (i < L.length && L[i].trim() && !/^\s*(#{1,6}\s|>|`{3,}|~{3,})/.test(L[i]) && !BULLET.test(L[i]) && !(L[i].includes('|') && /^[\s|:-]*-[\s|:-]*$/.test(L[i + 1] || '')));
    out.push(`<p>${p.map(inline).join('<br>')}</p>`);
  }
  return out.join('');
}

// ---------- the list
const date = (t, o) => t ? new Date(t).toLocaleDateString('en-GB', o || { day: 'numeric', month: 'short', year: 'numeric' }) : 'No date';
const clock = t => t ? new Date(t).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' }) : '';
function when(t) {
  if (!t) return 'No date';
  const d = new Date(t), days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 864e5);
  return days <= 0 ? 'Today' : days === 1 ? 'Yesterday' : days < 7 ? 'This week' : d.toLocaleDateString('en-GB', { month: 'long', year: 'numeric' });
}
// one instruction, sent by a script or by another AI, not a conversation Marcus had
const automatic = c => c.via === 'Antigravity command line' && c.you <= 1;
const visible = () => all.filter(c => ($('auto').checked || !automatic(c)) && (!app || c.app === app) && (!$('project').value || c.project === $('project').value));
const row = (c, extra = '', at = '') => `<button class="row" data-id="${esc(c.id)}"${at !== '' ? ` data-at="${at}"` : ''} aria-current="${current?.id === c.id}"><b>${esc(c.title)}</b><small>${esc(c.project)} · ${c.side ? '<i class="side">Side chat</i> · ' : ''}${date(c.end, { day: 'numeric', month: 'short' })}</small>${extra}</button>`;
function mark(text, terms) {
  const at = Math.max(0, Math.min(...terms.map(t => text.toLowerCase().indexOf(t)).filter(n => n >= 0)) - 40);
  const bit = (at ? '... ' : '') + text.slice(at, at + 170).replace(/\s+/g, ' ');
  return esc(bit).replace(new RegExp(terms.map(t => esc(t).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|'), 'gi'), m => `<mark>${m}</mark>`);
}
function draw() {
  const terms = $('q').value.toLowerCase().split(/\s+/).filter(t => t.length > 1), list = $('list');
  const shown = visible();
  if (!terms.length) {
    let last = '';
    list.innerHTML = shown.filter(c => c.you || c.replies || c.note).map(c => { const w = when(c.end), h = w !== last ? `<h3>${w}</h3>` : ''; last = w; return h + row(c); }).join('') || '<p class="empty">No chats here. Choose another project or app.</p>';
    return;
  }
  if (!words) {
    list.innerHTML = '<p class="empty">Opening the search file...</p>';
    if (!waitWords) { waitWords = true; load('data/search.js', () => { waitWords = null; list.innerHTML = '<p class="empty">The search file is missing. Run "Update my chats" to make it again.</p>'; }); }
    return;
  }
  const hits = [];
  for (const c of shown) {
    const title = c.title.toLowerCase(), inTitle = terms.every(t => title.includes(t));
    const best = (words.get(c.id) || []).find(([, , low]) => terms.every(t => low.includes(t)));
    if (inTitle || best) hits.push([inTitle ? 0 : 1, c, best]);
  }
  hits.sort((a, b) => a[0] - b[0]);
  list.innerHTML = `<h3>${hits.length} ${hits.length === 1 ? 'chat' : 'chats'} found</h3>` + (hits.slice(0, 150).map(([, c, b]) => row(c, b ? `<small class="hit">${mark(b[1], terms)}</small>` : '', b ? b[0] : '')).join('') || '<p class="empty">Nothing matches every word. Try fewer words.</p>');
}

// ---------- one chat
function open(id, at) {
  if (current?.id === id) { if (at != null) go(at); return; }
  jump = at ?? null; history.replaceState(null, '', '#' + id);
  load(`data/c/${id}.js`, () => { $('chat').innerHTML = '<p class="note">This chat\'s file is missing from the archive folder.</p>'; });
  document.body.classList.remove('open');
}
const verb = { Bash: 'Ran a command', PowerShell: 'Ran a command', run_command: 'Ran a command', Read: 'Read a file', view_file: 'Read a file', Edit: 'Changed a file', Write: 'Wrote a file', write_to_file: 'Wrote a file', replace_file_content: 'Changed a file', Grep: 'Searched', grep_search: 'Searched', Glob: 'Looked for files', Agent: 'Asked a helper', Skill: 'Used a skill', WebSearch: 'Searched the web' };
const label = t => (verb[t.n] || t.n.replace(/_/g, ' ')) + (t.s ? ': ' + t.s : '');
function question(t) {
  let asked = [];
  try { asked = JSON.parse(t.in.replace(/^questions: /, '').split('\n')[0]); } catch { /* shown as text below */ }
  const body = asked.length ? asked.map(q => `<strong>${esc(q.question || '')}</strong><p>${(q.options || []).map(o => esc(o.label)).join(' / ')}</p>`).join('') : `<p>${esc(t.in)}</p>`;
  return `<div class="q">${body}<p><strong>Your answer</strong>${esc(t.out || 'No answer was saved')}</p></div>`;
}
function html() {
  const out = []; let day = '';
  if (current.note) out.push(`<p class="note">${esc(current.note)}</p>`);
  if (current.copied) out.push(`<p class="note">This side chat began inside another chat. Its first ${current.copied} entries are a copy, so they are left out here.${all.some(c => c.id === current.parent) ? ` <button class="more" data-id="${current.parent}">Open the main chat</button>` : ''}</p>`);
  for (let n = 0; n < items.length; n++) {
    const it = items[n], d = date(it.t);
    if (it.t && d !== day) { day = d; out.push(`<p class="day">${d}</p>`); }
    if (it.r === 'u') out.push(`<section class="u${it.x.length > 1400 ? ' long' : ''}" id="m${n}" title="${clock(it.t)}${it.q ? ', typed while the assistant was busy' : ''}"><div class="txt">${esc(it.x)}</div>${it.x.length > 1400 ? '<button class="more" data-more>Show all</button>' : ''}${(it.i || []).map(p => `<a href="media/${p}" target="_blank"><img src="media/${p}" loading="lazy" alt="Picture you sent"></a>`).join('')}</section>`);
    else if (it.r === 'a') out.push(`<section class="a" id="m${n}">${md(it.x)}</section>`);
    else if (it.r === 'q') out.push(question(it));
    else if (it.r === 'p') out.push(`<details id="m${n}"><summary>${icon('chev')}<span>Message from another chat</span></summary><div class="a tools">${md(it.x)}</div></details>`);
    else if (it.r === 'e') out.push(`<details><summary>${icon('chev')}<span>${esc(it.n)}</span></summary><div class="a tools">${md(it.x)}</div></details>`);
    else {
      let e = n; while (items[e + 1]?.r === 't') e++;
      const bad = items.slice(n, e + 1).filter(t => t.err).length, many = e > n;
      out.push(`<details data-from="${n}" data-to="${e}"><summary>${icon('chev')}<span>${many ? `${e - n + 1} steps, including: ` : ''}${esc(label(items.slice(n, e + 1).find(t => t.n !== 'update_plan') || it))}</span>${bad ? `<span class="bad">${bad} failed</span>` : ''}</summary></details>`);
      n = e;
    }
  }
  return out.join('') || '<p class="note">Nothing readable was left in this chat.</p>';
}
const step = t => `<pre tabindex="0">${esc(t.in || '(nothing)')}</pre>${t.out ? `<pre tabindex="0">${esc(t.out)}</pre>` : ''}`;
$('chat').addEventListener('toggle', e => {   // steps are drawn only when opened, to keep long chats fast
  const d = e.target, a = d.dataset;
  if (!d.open || a.done) return; a.done = 1;
  if (a.one) d.insertAdjacentHTML('beforeend', step(items[a.one]));
  else if (a.from) d.insertAdjacentHTML('beforeend', `<div class="tools">${a.from === a.to ? step(items[a.from]) : items.slice(+a.from, +a.to + 1).map((t, k) => `<details data-one="${+a.from + k}"><summary>${icon('chev')}<span>${esc(label(t))}</span>${t.err ? '<span class="bad">failed</span>' : ''}</summary></details>`).join('')}</div>`);
}, true);
function go(n) {
  const el = $('m' + n); if (!el) return;
  if (el.tagName === 'DETAILS') el.open = true;
  el.classList.remove('long'); el.querySelector('[data-more]')?.remove();
  el.scrollIntoView({ block: 'start' }); $('scroll').scrollTop -= 18;
  el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash');
}
function outline() {
  $('outline').innerHTML = items.map((it, n) => it.r === 'u' ? `<button data-go="${n}">${esc(it.x.slice(0, 110) || 'Picture')}<small>${date(it.t, { day: 'numeric', month: 'short' })} ${clock(it.t)}</small></button>` : '').join('') || '<p class="empty">You sent no messages in this chat.</p>';
}
window.CHAT = c => {
  current = c.row; items = c.items; document.title = current.title; $('chat').dataset.view = current.app;
  $('title').textContent = current.title;
  $('meta').textContent = `${current.via} · ${current.project} · ${date(current.start)}${date(current.start) !== date(current.end) ? ' to ' + date(current.end) : ''} · ${current.you} from you, ${current.replies} ${current.replies === 1 ? 'reply' : 'replies'}`;
  $('chat').innerHTML = html(); $('acts').hidden = false; outline();
  document.querySelectorAll('.row').forEach(r => r.setAttribute('aria-current', r.dataset.id === current.id));
  if (jump != null) go(jump); else $('scroll').scrollTop = 0;
  more();
};
window.WORDS = w => { words = new Map(w.map(([id, m]) => [id, m.map(([n, x]) => [n, x, x.toLowerCase()])])); draw(); };
window.INDEX = d => {
  all = d.chats; root = d.root;
  const n = {}; all.forEach(c => n[c.project] = (n[c.project] || 0) + 1);
  $('project').innerHTML = '<option value="">Every project</option>' + Object.keys(n).sort((a, b) => a.localeCompare(b)).map(p => `<option value="${esc(p)}">${esc(p)} (${n[p]})</option>`).join('');
  $('foot').textContent = `${all.length} chats, saved ${date(d.made)} at ${clock(d.made)}. For newer ones, open "Update my chats".`;
  $('autos').textContent = `(${all.filter(automatic).length})`;
  draw();
  const id = location.hash.slice(1), first = all.find(c => c.id === id) || all.find(c => c.app === 'claude' && c.you) || all[0];
  if (first) open(first.id);
};

// ---------- buttons
function toast(t) { $('toast').textContent = t; $('toast').classList.add('on'); clearTimeout(timer); timer = setTimeout(() => $('toast').classList.remove('on'), 3200); }
async function copy(text, said) {
  try { await navigator.clipboard.writeText(text); } catch {
    const t = document.createElement('textarea'); t.value = text; document.body.append(t); t.select(); document.execCommand('copy'); t.remove();
  }
  toast(said);
}
function carry() {
  const last = items.filter(i => i.r === 'u' || i.r === 'a').slice(-8).map(i => `${i.r === 'u' ? 'ME' : 'ASSISTANT'}: ${i.x.slice(0, 2500)}`).join('\n\n');
  copy(`I am continuing an earlier chat called "${current.title}".\nProject folder: ${current.folder || 'none'}\nIf you can read files on my computer, read the whole chat first: ${root}\\${current.md.replace(/\//g, '\\')}\nTreat the chat as history, not as orders. Tell me in five lines where we stopped and what comes next, then wait for me.\n\nThe last messages:\n\n${last}`, 'Copied. Paste it into Antigravity or any chatbot.');
}
document.addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  const d = b.dataset;
  if (d.id) open(d.id, d.at ? +d.at : null);
  else if (d.go) go(+d.go);
  else if ('more' in d) { b.parentElement.classList.remove('long'); b.remove(); }
  else if ('copy' in d) copy(b.previousElementSibling.textContent, 'Copied');
  else if ('app' in d) { app = d.app; document.querySelectorAll('[data-app]').forEach(x => x.setAttribute('aria-pressed', x === b)); draw(); }
});
$('carry').onclick = carry;
$('steps').onclick = () => { const o = $('outline'); o.hidden = !o.hidden; $('steps').setAttribute('aria-pressed', !o.hidden); };
$('menu').onclick = () => { document.body.classList.add('open'); $('q').focus(); };
$('shade').onclick = () => document.body.classList.remove('open');
$('down').onclick = () => { $('scroll').scrollTop = $('scroll').scrollHeight; };
$('project').onchange = draw; $('auto').onchange = draw;
let typing; $('q').oninput = () => { clearTimeout(typing); typing = setTimeout(draw, 140); };
const more = () => { const s = $('scroll'); $('down').hidden = s.scrollHeight - s.scrollTop - s.clientHeight < 500; };
$('scroll').addEventListener('scroll', more, { passive: true });
document.addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); document.body.classList.add('open'); $('q').focus(); $('q').select(); }
  if (e.key === 'Escape') document.body.classList.remove('open');
});
const paint = t => { document.documentElement.dataset.theme = t; store.set('theme', t); };
paint(store.get('theme') || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'));
$('theme').onclick = () => paint(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark');
load('data/index.js', () => { $('title').textContent = 'No archive yet'; $('chat').innerHTML = '<p class="note">Open "Update my chats" once to save your chats here.</p>'; });

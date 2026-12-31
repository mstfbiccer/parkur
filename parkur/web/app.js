'use strict';
const $ = (s, r = document) => r.querySelector(s);
const el = (tag, props = {}, ...kids) => {
  const [kind, ...cls] = tag.split('.'), n = document.createElement(kind || 'div');
  if (cls.length) n.className = cls.join(' ');
  for (const [k, v] of Object.entries(props)) {
    if (k.startsWith('on')) n.addEventListener(k.slice(2), v);
    else if (k === 'c') n.style.setProperty('--c', `var(--c${v})`);
    else if (k === 'style') n.style.cssText += ';' + v;
    else if (k in n) n[k] = v; else n.setAttribute(k, v);
  }
  n.append(...kids.flat(Infinity).filter(x => x != null && x !== false));
  return n;
};
const mem = { get: (k, d) => { try { return JSON.parse(localStorage[k]) ?? d; } catch { return d; } }, set: (k, v) => { try { localStorage[k] = JSON.stringify(v); } catch { } } };
// Turkish text is the key; every other language is one file in /lang
const LANG = mem.get('lang', navigator.language.startsWith('tr') ? 'tr' : 'en'), LOCALE = LANG === 'tr' ? 'tr-TR' : LANG === 'en' ? 'en-US' : LANG;
let DICT = {};
const one = s => DICT._singular ? s.replace(new RegExp(`(^|[^\\d.,])1 (${DICT._singular})s\\b`, 'g'), '$11 $2') : s;  // "1 models" => "1 model"
const t = (s, ...a) => one((DICT[s] ?? s).replace(/\{(\d)\}/g, (_, i) => a[i]));
const api = async (path, method = 'GET', body) => {
  const r = await fetch('/api/' + path, { method, headers: { 'Content-Type': 'application/json', 'X-Lang': LANG }, body: method === 'GET' ? undefined : JSON.stringify(body || {}) });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(d.error || t('İşlem tamamlanamadı.'));
  return d;
};
const sr = text => el('span.sr', {}, text), h1 = (text, cls = '') => el('h1' + cls, { tabIndex: -1 }, text);
const x = () => el('span', { 'aria-hidden': 'true' }, '×');
/* Feedback: say() is heard only, toast() is seen and heard, fail() stays until it is closed or the next try */
const say = m => { const box = $('#say'); box.textContent = ''; setTimeout(() => { box.textContent = m; }, 60); };
let toastT;
const toast = m => { const box = $('#toast'); box.textContent = m; box.classList.add('on'); clearTimeout(toastT); toastT = setTimeout(() => box.classList.remove('on'), 8000); };
const errBox = () => $('dialog[open] .err') || $('#err');
const fail = m => { const box = errBox(), back = document.activeElement; box.replaceChildren(el('span.grow', {}, m), el('button.x', { type: 'button', 'aria-label': t('Hatayı kapat'), onclick() { box.replaceChildren(); back?.focus?.(); } }, x())); };
const tryDo = fn => async (...a) => { errBox()?.replaceChildren(); try { return await fn(...a); } catch (e) { fail(e.message); } };
const busy = (btn, label, fn) => { let on = false; return tryDo(async e => { e?.preventDefault(); if (on) return; on = true; const old = [...btn.childNodes]; btn.setAttribute('aria-disabled', 'true'); btn.replaceChildren(label); say(label); try { await fn(); } finally { on = false; btn.removeAttribute('aria-disabled'); btn.replaceChildren(...old); } }); };
/* Redrawing must not throw keyboard users back to the top: the element with the same data-f gets the focus again */
const keepFocus = (fn, fallback) => { const a = document.activeElement, f = a?.getAttribute?.('data-f'); fn(); if (a && a !== document.body && !a.isConnected) ((f && document.querySelector(`[data-f="${CSS.escape(f)}"]`)) || fallback?.())?.focus(); };
const calm = matchMedia('(prefers-reduced-motion: reduce)'), scrollTo_ = (n, block) => n?.scrollIntoView({ behavior: calm.matches ? 'auto' : 'smooth', block });
const morph = fn => { if (!document.startViewTransition || document.hidden) return fn(); document.startViewTransition(fn).ready.catch(() => { }); };
const nf = (v, d = 0) => v.toLocaleString(LOCALE, { minimumFractionDigits: d, maximumFractionDigits: d });
const cost = c => { if (!c) return ''; const d = c.value >= 1 ? 2 : c.value >= .01 ? 3 : 5, v = c.value && c.value < .00001 ? '<' + nf(.00001, 5) : nf(c.value, d); return c.cur === '$' ? '$' + v : v + ' ' + c.cur; };
const md = s => { const d = el('.md'); d.innerHTML = DOMPurify.sanitize(marked.parse(s), { FORBID_TAGS: ['img', 'style', 'form', 'input', 'svg', 'math'], FORBID_ATTR: ['style'] }); d.querySelectorAll('a').forEach(a => { a.target = '_blank'; a.rel = 'noreferrer'; });
  d.querySelectorAll('h1,h2,h3,h4,h5').forEach(h => h.replaceWith(el('h' + Math.min(6, +h.tagName[1] + 3), {}, [...h.childNodes])));  // below the model's own heading
  d.querySelectorAll('pre,table').forEach(n => { n.tabIndex = 0; }); return d; };

let S, page, leave = null, langs = {};
const load = async () => { S = await api('state'); };
const model = id => S.models.find(m => m.id === id);
const source = m => m.provider_id === 'colab' ? 'Colab' : S.providers.find(p => p.id === m.provider_id)?.name || '';
const NAV = [['sohbet', 'Sohbet'], ['yaris', 'Yarış'], ['tokenizer', 'Tokenizer'], ['modeller', 'Modeller']];

function side() {
  const i = Math.max(0, NAV.findIndex(n => n[0] === page[0])), nav = $('nav');
  if (!nav.children.length) nav.append(el('.pill'), ...NAV.map(([h, name]) => el('a', { href: '#' + h }, t(name))));
  nav.querySelectorAll('a').forEach((a, k) => { a.classList.toggle('on', k === i); k === i ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'); });
  const cur = nav.querySelectorAll('a')[i]; $('.pill').style.cssText = `transform:translateY(${cur.offsetTop}px);height:${cur.offsetHeight}px`;
  const isRun = page[0] === 'yaris', list = isRun ? S.runs : page[0] === 'sohbet' ? S.chats : [];
  const what = isRun ? t('Geçmiş yarışlar') : t('Geçmiş sohbetler'), box = $('#recent'); box.hidden = !list.length; box.setAttribute('aria-label', what);
  keepFocus(() => box.replaceChildren(el('h2.sr', {}, what), el('ul', {}, list.map(r => el('li.it' + (r.id === page[1] ? '.on' : ''), {},
    el('a.cut', { href: `#${page[0]}/${r.id}`, title: r.title, ...(r.id === page[1] && { 'aria-current': 'page' }) }, r.title, isRun && el('span.mut.cut.sub', {}, r.models.map(m => m.label).join(', '))),
    el('button.x', { 'aria-label': t('{0} kaydını sil', r.title), onclick: tryDo(async () => { await api(`${isRun ? 'runs' : 'chats'}/${r.id}`, 'DELETE'); await load(); say(t('Silindi')); if (page[1] === r.id) location.hash = page[0]; else side(); }) }, x()))))), () => $('#page h1'));
}
let first = true;
const go = tryDo(async () => {
  leave?.(); leave = null;
  page = (location.hash.slice(1) || 'sohbet').split('/');
  await load();
  const open = () => ({ yaris: page[1] ? runView : raceView, tokenizer: tokenView, modeller: modelsView }[page[0]] || chatView)(page[1]);
  let view, gone;
  try { view = await open(); } catch (e) {  // e.g. a deleted race: say so on the parent page instead of leaving it blank
    if (!page[1]) throw e;
    gone = e.message; page = [page[0]]; history.replaceState(0, '', '#' + page[0]); view = await open();
  }
  const moved = !first; first = false;
  morph(() => { $('#page').replaceChildren(view); side(); const h = $('#page h1'); document.title = `${h?.textContent || ''} | Parkur`; if (moved) h?.focus({ preventScroll: true }); });
  if (gone) fail(gone);
});
const chips = (picked, max, change, filter = () => true) => el('.row.wrap', { role: 'group', 'aria-label': t('Modeller') }, S.models.filter(filter).map(m => el('button.chip' + (picked.has(m.id) ? '.on' : ''), {
  c: m.color, type: 'button', title: source(m), 'aria-pressed': picked.has(m.id), onclick(e) {
    if (picked.has(m.id)) picked.delete(m.id); else if (picked.size >= max) return fail(t('En fazla {0} model seçilebilir.', max)); else picked.add(m.id);
    e.currentTarget.classList.toggle('on', picked.has(m.id)); e.currentTarget.setAttribute('aria-pressed', picked.has(m.id)); change();
  }
}, m.label)));
const pickSaved = (key, n) => { const v = new Set(mem.get(key, []).filter(model)); if (!v.size) S.models.slice(0, n).forEach(m => v.add(m.id)); return v; };
const track = () => el('img.pist', { src: '/pist.svg', alt: '' });
const noModels = () => el('.empty', {}, track(), h1(t('Önce kadroyu kur')), el('p.mut', {}, t('Bir provider bağla ya da Colab’dan bir model ekle. Sonra burada konuşturup yarıştırabilirsin.')), el('a.btn.pri', { href: '#modeller', style: 'justify-self:start' }, t('Modelleri aç')));

/* ---------- Sohbet */
async function chatView(id) {
  if (!S.models.length) return noModels();
  const turns = id ? await api('chats/' + id) : [], cid = id || crypto.randomUUID(), picked = pickSaved('chat', 1), ctl = new Set();
  let saved = !!id, running = false;
  leave = () => ctl.forEach(c => c.abort());
  const talk = el('.talk', { role: 'region', 'aria-label': t('Cevaplar'), tabIndex: 0 }), input = el('textarea', { rows: 1, placeholder: t('Bir şey sor'), 'aria-label': t('Mesaj'), 'aria-describedby': 'ipucu', oninput() { input.style.height = 'auto'; input.style.height = input.scrollHeight + 'px'; }, onkeydown(e) { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); } } });
  const think = el('input', { type: 'checkbox' }), btn = el('button.btn.pri', { type: 'submit' }, t('Gönder'));
  const answer = a => {
    const body = el('div'), foot = el('footer'), box = el('article.ans', { c: a.color, 'aria-label': a.label }, el('header', {}, el('i.dot'), el('h3', {}, a.label)), body, foot);
    let last = 0;
    const draw = force => {
      if (!force && performance.now() - last < 70) return; last = performance.now();
      const open = $('details', body)?.open;
      body.replaceChildren(...[a.reasoning && el('details.th', { open: open ?? false }, el('summary', {}, t('Thinking')), el('div', {}, a.reasoning)), a.text ? md(a.text) : !a.error && !a.stats && el('span.wait'), a.stats && !a.text && !a.error && el('p.mut', {}, t('Model boş cevap verdi.')), a.error && el('p.no-t', {}, a.error)].filter(Boolean));
      const s = a.stats;
      box.setAttribute('aria-busy', !s && !a.error); foot.replaceChildren(...(s ? [s.ttft != null && el('span', { title: t('Time to first token (TTFT): ilk token’a kadar geçen süre') }, t('TTFT {0} sn', nf(s.ttft, 1))), el('span', {}, t('{0} sn', nf(s.total, 1))), s.tps && el('span', {}, t('{0} token/sn', nf(s.tps))), el('span', {}, t('{0} token', nf(s.usage.out))), s.cost && el('span', {}, cost(s.cost)), s.finish === 'length' && el('span.no-t', {}, t('max token sınırında kesildi')),
        el('button.link', { onclick: tryDo(async () => { await navigator.clipboard.writeText(a.text); toast(t('Kopyalandı')); }) }, t('Kopyala'), sr(' ' + a.label))].filter(Boolean) : []));
    };
    draw(true); return { box, draw };
  };
  const turnEl = turn => { const as = turn.answers.map(answer); return { node: el('.turn' + (as.length > 1 ? '.many' : ''), {}, el('h2.ask', {}, sr(t('Soru:') + ' '), turn.q), el('.cols', { style: `--n:${as.length}` }, as.map(x => x.box))), as }; };
  const hello = el('.empty', {}, track(), h1(t('Aynı soruyu hepsine sor')), el('p.mut', {}, t('Yukarıdan bir model seçersen normal sohbet olur. Birden fazla seçersen cevaplar yan yana gelir, süre ve maliyetleriyle birlikte.')));
  turns.length ? talk.append(h1(turns[0].q, '.sr'), ...turns.map(u => turnEl(u).node)) : talk.append(hello);
  const send = tryDo(async () => {
    if (running) { ctl.forEach(c => c.abort()); return; }
    const q = input.value.trim(); if (!q) return;
    if (!picked.size) throw Error(t('Yukarıdan en az bir model seç.'));
    const turn = { q, answers: [...picked].map(i => ({ id: i, label: model(i).label, color: model(i).color, text: '', reasoning: '' })) };
    // each model only sees its own past answers
    const hist = i => turns.flatMap(p => { const a = p.answers.find(x => x.id === i && x.text) || null; return a ? [{ role: 'user', content: p.q }, { role: 'assistant', content: a.text }] : []; });
    const { node, as } = turnEl(turn), past = turn.answers.map(a => hist(a.id));
    if (hello.isConnected) hello.replaceWith(h1(q, '.sr')); talk.append(node); say(t('Cevap bekleniyor')); input.value = ''; input.style.height = 'auto'; turns.push(turn); running = true; btn.textContent = t('Durdur');
    scrollTo_(node, 'start');
    await Promise.all(turn.answers.map(async (a, i) => {
      const c = new AbortController(); ctl.add(c);
      try {
        const r = await fetch('/api/chat', { method: 'POST', signal: c.signal, headers: { 'Content-Type': 'application/json', 'X-Lang': LANG }, body: JSON.stringify({ model_id: a.id, thinking: think.checked, messages: [...past[i], { role: 'user', content: q }] }) });
        if (!r.ok) throw Error((await r.json()).error);
        const rd = r.body.pipeThrough(new TextDecoderStream()).getReader(); let buf = '';
        for (; ;) {
          const { done, value } = await rd.read(); if (done) break;
          const lines = (buf + value).split('\n'); buf = lines.pop();
          for (const l of lines) for (const [k, v] of Object.entries(JSON.parse(l))) k === 'text' || k === 'reasoning' ? a[k] += v : a[k] = v;
          as[i].draw(); if (talk.scrollHeight - talk.scrollTop - talk.clientHeight < 130) talk.scrollTop = 1e9;
        }
      } catch (e) { a.error = e.name === 'AbortError' ? t('Durduruldu.') : e.message; } finally { ctl.delete(c); as[i].draw(true); if (turn.answers.length > 1) say(a.error ? `${a.label}: ${a.error}` : t('{0} cevapladı', a.label)); }
    }));
    running = false; btn.textContent = t('Gönder'); if (turn.answers.length === 1) say(turn.answers[0].error || $('.md', as[0].box)?.textContent || ''); else say(t('Tüm cevaplar geldi'));
    await api('chats/' + cid, 'PUT', { title: turns[0].q, body: turns });
    if (!saved) { saved = true; if (page[0] === 'sohbet' && !page[1]) { history.replaceState(0, '', '#sohbet/' + cid); page = ['sohbet', cid]; } }
    await load(); side();
  });
  return el('.chat', {}, el('.top.row.wrap', {}, chips(picked, 4, () => mem.set('chat', [...picked])), el('span.grow'), el('label.row.sm.mut', { title: t('Desteklemeyen modellerde etkisi yok') }, think, t('Thinking açık'), sr('. ' + t('Desteklemeyen modellerde etkisi yok'))), el('button.btn.s', { onclick() { location.hash === '#sohbet' || !location.hash ? go() : location.hash = 'sohbet'; } }, t('Yeni sohbet'))),
    talk, el('.compose', {}, el('form.box', { onsubmit(e) { e.preventDefault(); send(); } }, input, btn), el('p.sr', { id: 'ipucu' }, t('Enter gönderir, Shift ve Enter yeni satır açar.'))));
}

/* ---------- Yarış */
async function raceView() {
  if (!S.models.length) return noModels();
  const qlangs = [...new Set(S.suites.map(s => s.lang).filter(Boolean))], ql = qlangs.includes(mem.get('qlang', LANG)) ? mem.get('qlang', LANG) : 'en', shown = S.suites.filter(s => !s.lang || s.lang === ql);
  const picked = pickSaved('race', 2), chosen = new Set(mem.get('suites-' + ql, [shown[0].id]).filter(i => shown.some(s => s.id === i)));
  const temp = el('input', { type: 'number', min: 0, max: 2, step: .1, value: mem.get('temp', 0), style: 'width:90px', oninput() { mem.set('temp', +temp.value); } }), extra = el('textarea', { rows: 3, value: mem.get('extra', ''), placeholder: t('Örneğin: Sen bankamızın asistanısın. Yalnızca Türkçe ve kibar cevap ver.'), oninput() { mem.set('extra', extra.value); } });
  const same = el('input', { type: 'checkbox', checked: mem.get('same', false), 'aria-describedby': 'same-d', onchange() { mem.set('same', same.checked); temp.disabled = same.checked; } }); temp.disabled = same.checked;
  const info = el('span.mut', { role: 'status' }), start = el('button.btn.pri', {}, t('Yarışı başlat'));
  const upd = () => {
    mem.set('race', [...picked]); mem.set('suites-' + ql, [...chosen]);
    const n = shown.filter(s => chosen.has(s.id)).reduce((a, s) => a + s.groups.reduce((b, g) => b + g.cases.length, 0), 0);
    info.textContent = t('{0} model, {1} soru', picked.size, n); start.disabled = !picked.size || !n;
  };
  start.onclick = busy(start, t('Başlıyor'), async () => { location.hash = 'yaris/' + (await api('runs', 'POST', { models: [...picked], suites: [...chosen], temperature: +temp.value, extra: extra.value, same: same.checked })).id; });
  const card = s => {
    const n = s.groups.reduce((b, g) => b + g.cases.length, 0), id = 's-' + s.id, box = el('input', { type: 'checkbox', id, checked: chosen.has(s.id), 'aria-describedby': id + '-d', onchange() { box.checked ? chosen.add(s.id) : chosen.delete(s.id); c.classList.toggle('on', box.checked); upd(); } });
    const more = el('button.link.sm', { 'aria-expanded': 'false', 'aria-controls': id + '-q', onclick() { more.setAttribute('aria-expanded', c.classList.toggle('open')); } }, el('span.sr', { lang: s.lang || LANG }, s.name + ', '), t('{0} soru', n));
    // the whole card is a bigger click target for the mouse; the checkbox is the real control
    const c = el('li.suite.box' + (chosen.has(s.id) ? '.on' : ''), { onclick(e) { if (!e.target.closest('button,.qs,label,input')) box.click(); } },
      el('.row', {}, box, el('h3.grow', {}, el('label', { htmlFor: id, lang: s.lang || LANG }, s.name)), more, s.own && (s.lines ? el('button.link.sm', { onclick: () => ownSuite(s) }, t('Düzenle'), sr(' ' + s.name)) : el('button.link.sm', { onclick: tryDo(() => saveFile(`suites/${s.id}/export`)) }, t('Dosyaya aktar'), sr(' ' + s.name))), s.own && el('button.x', { 'aria-label': t('{0} setini sil', s.name), onclick: tryDo(async () => { await api('suites/' + s.id, 'DELETE'); say(t('Silindi')); go(); }) }, x())),
      el('p.mut.sm', { id: id + '-d', lang: s.lang || LANG }, s.desc), el('.qs', { id: id + '-q', lang: s.lang || LANG }, el('div', {}, s.groups.map(g => [el('h4.sm', {}, g.name), el('ul.sm.mut', {}, g.cases.map(q => el('li', {}, q)))]))));
    return c;
  };
  upd();
  return el('.pad', {}, el('.head', {}, h1(t('Yarış')), track()), el('section', { style: 'display:grid;gap:9px' }, el('h2', {}, t('Kim koşuyor?')), el('.row.wrap', {}, chips(picked, 8, upd), el('a.link.sm', { href: '#modeller' }, t('Model ekle')))),
    el('section', { style: 'display:grid;gap:9px' }, el('.row.wrap', {}, el('h2', {}, t('Hangi testler?')), el('.seg.grow', { role: 'group', 'aria-label': t('Soru dili') }, qlangs.map(k => el('button' + (k === ql ? '.on' : ''), { lang: k, 'aria-pressed': k === ql, onclick() { mem.set('qlang', k); go(); } }, langs[k] || k))), el('button.btn.s', { onclick: () => ownSuite() }, t('Kendi setini ekle'))), el('ul.suites', {}, shown.map(card))),
    el('details.box.in.set', { open: !!(mem.get('extra', '') || mem.get('temp', 0) || mem.get('same', false)) }, el('summary', {}, t('Yarış ayarları')), el('.two', { style: 'margin-top:12px' }, el('label.f', {}, t('Kendi system prompt’un'), extra, el('span.mut.sm', { style: 'font-weight:400' }, t('Her sorunun başına eklenir. Kendi prompt’unun guardrail ve görev sonuçlarını nasıl değiştirdiğini böyle ölçersin.'))), el('label.f', {}, t('Temperature'), temp, el('span.mut.sm', { style: 'font-weight:400' }, t('API modellerinde geçerli, 0 en tutarlı sonucu verir. Colab modelleri her zaman greedy koşar.')))),
      el('div', { style: 'margin-top:12px' }, el('label.row.sm', { style: 'font-weight:600' }, same, t('Herkes aynı koşulda')), el('p.mut.sm', { id: 'same-d' }, t('Colab modelleri bu yarışta base kutusuna bakılmadan düz few-shot prompt ile koşar, temperature herkes için 0 olur. API modellerinin chat template’i ve donanımı değiştirilemez, sonuç sayfası bunu ayrıca belirtir.')))),
    el('.bar.row', {}, start, info));
}
function dialog(title, ...kids) { const d = el('dialog', { onclose: () => d.remove(), 'aria-labelledby': 'dlg' }, el('form', { onsubmit: e => e.preventDefault() }, el('h2', { id: 'dlg', tabIndex: -1 }, title), el('.err', { role: 'alert' }), kids)); document.body.append(d); d.showModal(); return d; }
function ownSuite(old) {
  const name = el('input', { value: old?.name || '', placeholder: t('Örneğin: Müşteri soruları') }), ins = el('input', { value: old?.groups[0].instruction || '', placeholder: t('Kısa ve net cevap ver.') }), lines = el('textarea', { rows: 8, value: old?.lines || '', 'aria-describedby': 'kural', placeholder: t('Türkiye’nin başkenti neresi? => Ankara\nBir düzine kaç eder? => 12 | on iki') }), ok = el('button.btn.pri', {}, t('Seti kaydet'));
  const use = id => { const k = 'suites-' + mem.get('qlang', LANG); mem.set(k, [...new Set([...mem.get(k, []), id])]); d.close(); go(); };
  const file = el('input', { type: 'file', accept: '.json,application/json', hidden: true, 'aria-label': t('Dosyadan al'), onchange: tryDo(async () => { const f = file.files[0]; file.value = ''; if (!f) return; const r = await api('suites/import', 'POST', { text: await f.text() }); use(r.id); toast(t('{0} eklendi', r.name)); }) });
  const d = dialog(old ? t('Seti düzenle') : t('Kendi setini ekle'), el('label.f', {}, t('Ad'), name), el('label.f', {}, t('Modele verilecek instruction'), ins), el('label.f', {}, t('Sorular'), lines), el('div.sm.mut', { id: 'kural' }, el('p', {}, t('Her satıra bir soru, => işaretinden sonra kural:')), el('ul.rules', {}, [['Ankara | Angora', t('biri geçsin')], ['=Ankara', t('cevap birebir bu olsun')], ['!İstanbul', t('bu kelime geçmesin')], ['/^A\\w+$/', t('regex uysun')]].map(([k, v]) => el('li', {}, el('code', {}, k), ' ', v)))), el('.row.wrap', {}, ok, el('button.btn', { type: 'button', onclick: () => d.close() }, t('Vazgeç')), el('span.grow'), old ? el('button.btn', { type: 'button', onclick: tryDo(() => saveFile(`suites/${old.id}/export`)) }, t('Dosyaya aktar')) : el('button.btn', { type: 'button', onclick: () => file.click() }, t('Dosyadan al')), !old && file));
  ok.onclick = busy(ok, t('Kaydediliyor'), async () => { const r = await api('suites', 'POST', { id: old?.id, name: name.value, instruction: ins.value, lines: lines.value }); use(r.id); });
}
/* The server either saves through the desktop's own dialog or hands the text back for a browser download */
async function saveFile(path, body) {
  const r = await api(path, 'POST', body);
  if (r.cancelled) return false;
  if (r.text != null) { const url = URL.createObjectURL(new Blob([r.text], { type: 'text/plain' })), a = el('a', { href: url, download: r.name }); document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 5000); }
  toast(t('{0} kaydedildi', r.saved || r.name)); return true;
}
function exportRun(id) {
  const item = (format, name, text) => { const b = el('button.tile', { type: 'button' }, el('b', {}, name), el('span.sm.mut', {}, text)); b.onclick = tryDo(async () => { if (await saveFile(`runs/${id}/export`, { format })) d.close(); }); return b; };
  const d = dialog(t('Yarışı dışa aktar'), el('.tiles.two-up', {}, item('html', t('Rapor (HTML)'), t('Tarayıcıda açılır, yazdırılır, birine gönderilir.')), item('csv', t('Tablo (CSV)'), t('Excel ya da Google E-Tablolar için, her cevap bir satır.')), item('md', 'Markdown', t('Blog yazısı ya da GitHub için özet tablo.')), item('json', 'JSON', t('Kendi kodunla işlemek için bütün veriler.'))),
    el('p.mut.sm', {}, t('Dosyada sorular, cevaplar ve yazdıysan kendi system prompt’un olur. API anahtarların olmaz.')),
    el('.row', {}, el('button.btn', { type: 'button', onclick: tryDo(async () => { const r = await api(`runs/${id}/copy`, 'POST'); await navigator.clipboard.writeText(r.text); d.close(); toast(t('Tablo Markdown olarak kopyalandı')); }) }, t('Tabloyu kopyala')), el('button.btn', { type: 'button', onclick: () => d.close() }, t('Kapat'))));
}
async function runView(id) {
  const run = await api('runs/' + id), cfg = run.config, M = cfg.models, res = new Map(M.map(m => [m.id, []])), open = new Set();
  let last = 0, timer, alive = true, hit = null;
  const caseList = cfg.suites.flatMap(s => s.groups.flatMap(g => g.cases.map(c => ({ s, g, c, key: s.id + '/' + c.id }))));
  const order = new Map(caseList.map((x, i) => [x.key, i])), q = r => caseList[order.get(r.suite_id + '/' + r.case_id)];
  const isBpb = s => s.kind === 'bpb', find = (m, x) => res.get(m.id).find(r => r.suite_id + '/' + r.case_id === x.key);
  const scored = m => res.get(m.id).filter(r => r.score != null && !isBpb(q(r).s));
  const pct = m => { const a = scored(m); return a.length ? a.reduce((x, r) => x + r.score, 0) / a.length : null; };
  const pctText = m => { const v = pct(m); return v == null ? (res.get(m.id).length ? '' : '–') : LANG === 'tr' ? '%' + nf(v * 100) : nf(v * 100) + '%'; };
  const verdict = r => r.score == null ? t('Hata') : r.score ? t('Doğru') : t('Yanlış');
  const stat = m => {
    const a = res.get(m.id).filter(r => r.stats.usage), sum = f => a.reduce((x, r) => x + (f(r) || 0), 0), avg = f => { const v = a.map(f).filter(x => x != null); return v.length ? v.reduce((x, y) => x + y, 0) / v.length : null; };
    const cs = a.filter(r => r.stats.cost); return { tps: avg(r => r.stats.tps), ttft: avg(r => r.stats.ttft), total: avg(r => r.stats.total), tok: sum(r => r.stats.usage.in + r.stats.usage.out), cost: cs.length ? { value: cs.reduce((x, r) => x + r.stats.cost.value, 0), cur: cs[0].stats.cost.cur } : null };
  };
  const status = el('p.mut'), act = el('.row'), lanes = el('ul.lanes.box', { 'aria-label': t('Sıralama') }), table = el('.box.scroll', { role: 'region', 'aria-label': t('Sonuç tablosu'), tabIndex: 0 }), note = el('p.mut.sm');
  const lane = new Map(M.map(m => {
    const track = el('.track', { role: 'group', 'aria-label': t('{0} cevapları. Ok tuşlarıyla gez.', m.label), onkeydown(e) {
      const all = [...track.querySelectorAll('button')], i = all.indexOf(document.activeElement), to = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: all.length - 1 }[e.key];
      if (to == null || !all[to]) return; e.preventDefault(); all.forEach((b, k) => { b.tabIndex = k === to ? 0 : -1; }); all[to].focus();
    } }), p = el('.pct.num'), sp = el('.spd.sm.mut.num', { style: 'text-align:right' });
    const tags = el('ul.tags', { 'aria-label': t('Koşullar') });
    return [m.id, { track, p, sp, tags, node: el('li.lane', { c: m.color, style: `view-transition-name:lane-${m.id}` }, el('div', {}, el('.row', {}, el('i.dot'), el('h2.cut', { title: m.model }, m.label)), el('.mut.sub', { style: 'padding-left:16px' }, source(m) || m.provider_id), tags), track, p, sp) }];
  }));
  const warn = el('p.warn.sm');
  const drawConditions = () => { M.forEach(m => lane.get(m.id).tags.replaceChildren(...run.conditions[m.id].map(x => el('li', {}, x)))); warn.textContent = run.warning; warn.hidden = !run.warning; };
  const jump = r => { const x = q(r); hit = x.key; open.add(x.s.id + '/' + x.g.name); drawTable(); const c = $('.case.hit'); scrollTo_(c, 'center'); $('.q', c)?.focus({ preventScroll: true }); };
  const drawLane = (m, fresh = 0) => {
    const L = lane.get(m.id), a = [...res.get(m.id)], n = m.total;
    if (run.status !== 'running') a.sort((x, y) => order.get(x.suite_id + '/' + x.case_id) - order.get(y.suite_id + '/' + y.case_id));
    const at = document.activeElement?.parentNode === L.track ? document.activeElement.dataset.f : null;
    keepFocus(() => L.track.replaceChildren(...a.map((r, i) => { const x = q(r), b = isBpb(x.s), k = r.score == null ? 'er' : b || r.score ? 'ok' : 'no'; return el('button.step.' + k + (i >= a.length - fresh ? '.f' : ''), { 'data-f': 'r' + r.id, tabIndex: (at ? at === 'r' + r.id : !i) ? 0 : -1, title: `${x.c.q.slice(0, 90)}\n${r.reason}`, 'aria-label': `${t('Soru {0}', i + 1)}, ${x.g.name}: ${b ? r.reason : verdict(r)}. ${b ? '' : r.reason}`, onclick: () => jump(r) }); }), ...Array.from({ length: Math.max(0, n - a.length) }, () => el('i.step'))));
    L.p.textContent = pctText(m); const s = stat(m); L.sp.textContent = s.tps ? t('{0} token/sn', nf(s.tps)) : '';
  };
  const mark = (r, ok) => tryDo(async () => { await api('results/' + r.id, 'POST', { ok }); r.score = +ok; r.reason = t('Elle işaretlendi'); M.forEach(m => drawLane(m)); drawTable(); say(`${verdict(r)}. ${M.map(m => m.label + ' ' + pctText(m)).join(', ')}`); });
  const drawTable = () => keepFocus(() => {
    const W = M.length + 1, bodies = [];
    for (const s of cfg.suites) {
      const rows = [], L = { lang: s.lang || LANG };
      if (cfg.suites.length > 1) rows.push(el('tr.sec', {}, el('th', { colSpan: W, scope: 'rowgroup', ...L }, s.name)));
      for (const g of s.groups) {
        const key = s.id + '/' + g.name, xs = g.cases.map(c => ({ s, g, c, key: s.id + '/' + c.id })), vals = M.map(m => { const r = xs.map(x => find(m, x)).filter(r => r?.score != null); return { n: r.length, sum: r.reduce((a, b) => a + b.score, 0), er: xs.filter(x => find(m, x)?.score === null).length }; });
        const rate = v => v.n ? v.sum / v.n : null, all = vals.map(rate).filter(v => v != null), best = all.length > 1 && Math.min(...all) !== Math.max(...all) ? (isBpb(s) ? Math.min : Math.max)(...all) : null;
        const toggle = () => { open.has(key) ? open.delete(key) : open.add(key); hit = null; drawTable(); };
        rows.push(el('tr.grp' + (open.has(key) ? '.open' : ''), { onclick: toggle }, el('th', { scope: 'row' }, el('button', { 'aria-expanded': open.has(key), 'data-f': key, ...L }, el('span.car', { 'aria-hidden': 'true' }, '›'), g.name)),
          vals.map((v, i) => { const win = best != null && rate(v) === best; return el('td.v.num' + (win ? '.win' : ''), {}, v.n ? [isBpb(s) ? nf(v.sum / v.n, 2) + ' BPB' : `${nf(v.sum)}/${v.n}`, win && sr(' ' + t('en iyi')), v.er ? el('span.no-t', {}, ' ' + t('{0} hata', v.er)) : '', !isBpb(s) && el('.meter', { c: M[i].color, 'aria-hidden': 'true' }, el('i', { style: `width:${rate(v) * 100}%` }))] : v.er ? el('span.no-t', {}, t('{0} hata', v.er)) : isBpb(s) && M[i].provider_id !== 'colab' ? t('API’de yok') : '–'); })));
        if (open.has(key)) rows.push(el('tr', {}, el('td', { colSpan: W }, xs.map(x => el('section.case' + (hit === x.key ? '.hit' : ''), {}, el('h3.q', { tabIndex: -1, ...L }, x.c.q), el('.cols', {}, M.map(m => {
          const r = find(m, x); if (!r) return null; const b = isBpb(s), ok = !!r.score;
          return el('article.a', { c: m.color, 'aria-label': m.label }, el('.row', {}, el('i.dot'), el('h4.grow.cut', {}, m.label), b ? el('b.num', {}, r.score == null ? '' : nf(r.score, 3)) : el(ok ? 'span.ok-t' : 'span.no-t', {}, verdict(r))), r.output && el('pre', { tabIndex: 0, ...L }, r.output), el('.row.sm.mut', {}, el('span.grow', {}, r.reason), !b && r.score != null && el('button.link', { 'data-f': 'm' + r.id, onclick: mark(r, !ok) }, ok ? t('Yanlış say') : t('Doğru say'), sr(': ' + m.label))));
        })))))));
      }
      bodies.push(el('tbody', {}, rows));
    }
    const st = M.map(stat), line = (title, f) => st.some(s => f(s)) && el('tr', {}, el('th.mut', { scope: 'row' }, title), st.map(s => el('td.v.num', {}, f(s) || '–')));
    bodies.push(el('tbody', {}, cfg.suites.length > 1 && el('tr.sec', {}, el('th', { colSpan: W, scope: 'rowgroup' }, t('Hız ve maliyet'))), line(t('Time to first token'), s => s.ttft != null && t('{0} sn', nf(s.ttft, 2))), line(t('Cevap süresi'), s => s.total != null && t('{0} sn', nf(s.total, 1))), line(t('Hız'), s => s.tps && t('{0} token/sn', nf(s.tps))), line(t('Toplam token'), s => s.tok && nf(s.tok)), line(t('Maliyet'), s => cost(s.cost))));
    table.replaceChildren(el('table.m', {}, el('caption.sr', {}, run.title), el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, t('Konu')), M.map(m => el('th.v', { scope: 'col' }, m.label)))), bodies));
  });
  let half = false;
  const head = () => {
    const live = run.status === 'running', left = M.reduce((a, m) => a + m.total - res.get(m.id).length, 0);
    status.textContent = live ? (run.colab || (left ? t('{0} cevap bekleniyor', left) : t('Bitiyor'))) : run.status === 'done' ? t('{0} saniyede bitti', nf(run.finished - run.created)) : t('Durduruldu. ') + (run.note || '');
    keepFocus(() => act.replaceChildren(...(live ? [el('button.btn.s', { onclick: tryDo(() => api(`runs/${id}/stop`, 'POST')) }, t('Durdur'))] : [el('button.btn.s', { onclick: () => exportRun(id) }, t('Dışa aktar')), M.every(m => model(m.id)) && el('button.btn.s', { onclick: tryDo(async () => { location.hash = 'yaris/' + (await api('runs', 'POST', { models: M.map(m => m.id), suites: cfg.suites.map(s => s.id), ...cfg.setup })).id; }) }, t('Tekrar koş'))].filter(Boolean))), () => $('#page h1'));
    if (live && !half && left * 2 <= M.reduce((a, m) => a + m.total, 0)) { half = true; say(t('Yarışın yarısı tamamlandı')); }
    const ns = cfg.suites.filter(s => !isBpb(s)).map(s => s.groups.reduce((a, g) => a + g.cases.length, 0));
    note.textContent = ns.length && Math.max(...ns) < 50 ? t('Soru sayısı az. Birkaç soruluk fark şans olabilir, kesin hüküm için kendi setini büyüt. Kuralla verilen puan yanılabilir: cevaba bakıp elle düzeltebilirsin.') : '';
  };
  const take = rs => { const n = new Map(); for (const r of rs) { res.get(r.model_id)?.push(r); n.set(r.model_id, (n.get(r.model_id) || 0) + 1); last = Math.max(last, r.id); } M.forEach(m => drawLane(m, run.status === 'running' ? n.get(m.id) || 0 : 0)); };
  const sort = () => lanes.replaceChildren(...[...M].sort((a, b) => run.status === 'running' ? 0 : (pct(b) ?? -1) - (pct(a) ?? -1)).map(m => lane.get(m.id).node));
  const poll = async () => {
    if (!alive) return;
    try {
      const d = await api(`runs/${id}?after=${last}`), ended = run.status === 'running' && d.status !== 'running';
      const moved = JSON.stringify([d.conditions, d.warning]) !== JSON.stringify([run.conditions, run.warning]), news = moved && d.warning;
      Object.assign(run, { status: d.status, finished: d.finished, note: d.note, colab: d.colab, conditions: d.conditions, warning: d.warning });
      if (!alive) return;
      if (moved) drawConditions();
      if (ended) { await load(); morph(() => { take(d.results); sort(); head(); drawTable(); side(); }); say(`${t('Yarış bitti')}. ${[...M].sort((a, b) => (pct(b) ?? -1) - (pct(a) ?? -1)).map(m => `${m.label} ${pctText(m) || t('Hata')}`).join(', ')}${news ? '. ' + news : ''}`); return; }
      if (d.results.length) { take(d.results); if (!open.size) drawTable(); }
      head();
      if (news) say(news);
    } catch (e) { status.textContent = t('Uygulamaya ulaşılamıyor, yeniden deneniyor.'); }
    timer = setTimeout(poll, 600);
  };
  leave = () => { alive = false; clearTimeout(timer); };
  take(run.results); sort(); head(); drawTable(); drawConditions(); if (run.status === 'running') timer = setTimeout(poll, 400);
  return el('.pad', {}, el('.row.wrap', {}, el('div.grow', {}, h1(run.title), status, (cfg.setup?.same || cfg.setup?.extra) && el('p.mut.sm.cut', { title: cfg.setup.extra }, [cfg.setup.same && t('Herkes aynı koşulda'), cfg.setup.extra && t('Kendi system prompt’un') + ': ' + cfg.setup.extra.slice(0, 90)].filter(Boolean).join('. '))), act), warn, lanes, table, note);
}

/* ---------- Tokenizer */
async function tokenView() {
  const TEXTS = LANG === 'tr' ? { [t('Uzun kelime')]: 'Çekoslovakyalılaştıramadıklarımızdan', [t('Günlük')]: 'Yarın akşam arkadaşlarla buluşup Kadıköy’de çay içeceğiz, sen de gelsene.', [t('Hukuk')]: 'Veri sorumlusu, kişisel verilerin hukuka aykırı olarak işlenmesini önlemek amacıyla gerekli tedbirleri almakla yükümlüdür.', [t('Teknik')]: 'Sunucu isteği aldıktan sonra önbelleği kontrol eder, kayıt bulunamazsa veritabanına bağlanır.', [t('Kod')]: 'def selamla(isim: str) -> str:\n    return f"Merhaba {isim}"' } : { [t('Uzun kelime')]: 'Antidisestablishmentarianism', [t('Günlük')]: 'We are meeting friends for tea by the harbour tomorrow evening, come along.', [t('Hukuk')]: 'The data controller shall take the technical and organisational measures necessary to prevent unlawful processing of personal data.', [t('Teknik')]: 'After receiving the request, the server checks the cache and queries the database if no entry is found.', [t('Kod')]: 'def greet(name: str) -> str:\n    return f"Hello {name}"', Türkçe: 'Çekoslovakyalılaştıramadıklarımızdan' };
  const repos = mem.get('repos', ['BILGEM-AI/Bilge-9B-base', 'Qwen/Qwen3-8B']), picked = new Set(mem.get('tokapi', []).filter(model));
  const text = el('textarea', { rows: 3, value: mem.get('toktext', TEXTS[t('Uzun kelime')]), 'aria-label': t('Metin') }), out = el('div', { style: 'display:grid;gap:10px' }), list = el('ul.row.wrap'), add = el('input', { placeholder: t('kullanıcı/model'), style: 'width:210px', 'aria-label': t('Hugging Face modeli') });
  const drawList = () => { mem.set('repos', repos); list.replaceChildren(...repos.map((r, i) => el('li.chip.on', { c: i % 8 }, r, el('button.x', { 'aria-label': t('{0} kaldır', r), onclick: () => { repos.splice(i, 1); drawList(); add.focus(); } }, x())))); };
  const addForm = el('form.row', { style: 'margin-top:8px', onsubmit(e) { e.preventDefault(); const v = add.value.trim(); if (v && !repos.includes(v)) repos.push(v); add.value = ''; drawList(); say(t('{0} eklendi', v)); } }, add, el('button.btn.s', {}, t('Ekle')));
  const btn = el('button.btn.pri', {}, t('Token’lara ayır ve karşılaştır'));
  btn.onclick = busy(btn, t('Token’lara ayrılıyor'), async () => {
    mem.set('toktext', text.value); const body = text.value;
    const jobs = [...repos.map((r, i) => ({ label: r, color: i % 8, body: { repo: r } })), ...[...picked].map(i => ({ label: model(i).label, color: model(i).color, body: { model_id: i } }))];
    const rs = await Promise.all(jobs.map(j => api('tokenize', 'POST', { ...j.body, text: body }).then(r => ({ ...j, ...r }), e => ({ ...j, error: e.message }))));
    const good = rs.filter(r => r.count).sort((a, b) => a.count - b.count), max = Math.max(...good.map(r => r.count), 1), n = [...body].length;
    morph(() => out.replaceChildren(...[...good, ...rs.filter(r => !r.count)].map(r => el('article.box.in', { c: r.color }, el('.row', {}, el('i.dot'), el('h2.grow.cut', {}, r.label), r.error ? el('span.no-t.sm', {}, r.error) : [el('span.mut.sm.num', {}, t('token başına {0} karakter', nf(n / r.count, 1))), el('.pct.num', { style: 'min-width:70px' }, nf(r.count), sr(' token'))]), r.count && el('.meter', { style: 'margin:8px 0', 'aria-hidden': 'true' }, el('i', { style: `width:${r.count / max * 100}%` })), r.pieces ? el('.pieces', { tabIndex: 0, role: 'img', 'aria-label': t('Token’lar: {0}', r.pieces.filter(p => p.trim()).join(', ')) }, r.pieces.map(p => p && el('span', {}, p))) : r.count && el('p.mut.sm', {}, t('API token’ları tek tek göstermiyor. Sayı, provider’ın bildirdiği token kullanımından ölçüldü.'))))));
    say(good.length ? good.map(r => `${r.label}: ${t('{0} token', nf(r.count))}`).join(', ') : rs[0]?.error || '');
  });
  drawList();
  return el('.pad', {}, el('div', {}, h1('Tokenizer'), el('p.mut', {}, t('Aynı metni kim daha az token’a bölüyor? Az token, daha ucuz ve daha hızlı Türkçe demek.'))), el('.box.in', { style: 'display:grid;gap:12px' }, text, el('.row.wrap', {}, Object.entries(TEXTS).map(([k, v]) => el('button.btn.s', { onclick: () => { text.value = v; } }, k))),
    el('div', {}, el('h2', { style: 'margin-bottom:6px' }, t('Hugging Face tokenizer’ları')), list, addForm), S.models.some(m => m.provider_id !== 'colab') && el('div', {}, el('h2', { style: 'margin-bottom:6px' }, t('API modelleri')), el('.row.wrap', {}, chips(picked, 6, () => mem.set('tokapi', [...picked]), m => m.provider_id !== 'colab'))), el('.row', {}, btn)), out);
}

/* ---------- Modeller */
async function connectHelper() {
  const c = await api('mcp'), q = s => /[\s'"$`\\()&;]/.test(s) ? (c.windows ? `"${s}"` : `'${s.replaceAll("'", "'\\''")}'`) : s;
  const block = (title, text, code) => el('section', { style: 'display:grid;gap:6px' }, el('h3', {}, title), el('p.mut.sm', {}, text), el('pre.snip', { tabIndex: 0, role: 'group', 'aria-label': title }, code),
    el('button.btn.s', { type: 'button', style: 'justify-self:start', onclick: tryDo(async () => { await navigator.clipboard.writeText(code); toast(t('Kopyalandı')); }) }, t('Kopyala'), sr(' ' + title)));
  const d = dialog(t('Asistana bağla'), el('p.mut', {}, t('Bağladıktan sonra şöyle yazabilirsin: “System prompt’umu Parkur’da test et, nerede bozulduğunu göster.”')),
    block('Claude Code', t('Terminalde bir kez çalıştır.'), `claude mcp add --scope user parkur -- ${[c.command, ...c.args].map(q).join(' ')}`),
    block(t('Claude Desktop, Cursor ve diğerleri'), t('Uygulamanın MCP ayar dosyasına ekle, sonra uygulamayı yeniden aç. Dosyada başka sunucular varsa yalnızca parkur satırlarını al.'), JSON.stringify({ mcpServers: { parkur: { command: c.command, args: c.args } } }, null, 2)),
    el('p.mut.sm', {}, t('Asistan sorularını, cevaplarını ve model listeni görür. API anahtarlarını göremez. Başlattığı yarışlar senin hesabından harcar.')), el('.row', {}, el('button.btn', { type: 'button', onclick: () => d.close() }, t('Kapat'))));
}
async function modelsView(sel) {
  const isC = sel === 'colab' || !S.providers.length && sel, cur = isC ? null : S.providers.find(p => p.id === sel) || S.providers[0];
  const rows = el('ul.list', { tabIndex: 0, 'aria-label': t('Kadro') }), kadro = el('h2', { tabIndex: -1 }, t('Kadro'));
  const helper = el('section.box.in', { style: 'display:grid;gap:8px' }, el('h2', {}, t('Claude ile kullan')), el('p.mut.sm', {}, t('Yarışları Claude’a ya da başka bir asistana yazarak başlat. Sonuçlar burada da görünür.')), el('button.btn.s', { style: 'justify-self:start', onclick: tryDo(connectHelper) }, t('Asistana bağla')));
  const roster = el('section.box', {}, el('.in', {}, kadro, el('p.mut.sm', {}, t('Sohbette ve yarışta seçebileceğin modeller.'))), rows);
  const drawRoster = () => rows.replaceChildren(...(S.models.length ? S.models.map(m => el('li.li', { c: m.color }, el('i.dot'), el('span.grow.cut', { title: m.model }, m.label), el('span.mut.sm', {}, source(m)), el('button.x', { 'aria-label': t('{0} modelini çıkar', m.label), onclick: tryDo(async () => { await api('models/' + m.id, 'DELETE'); await load(); drawRoster(); redraw?.(); say(t('{0} kadrodan çıkarıldı', m.label)); kadro.focus(); }) }, x()))) : [el('li.li.mut', {}, t('Henüz model yok. Yandan ekle.'))]));
  let redraw; drawRoster();
  const added = async name => { await load(); drawRoster(); redraw?.(); toast(t('{0} kadroya eklendi', name)); };
  const tabs = el('.row.wrap', {}, S.providers.map(p => el('a.btn.s' + (p === cur ? '.pri' : ''), { ...(p === cur && { 'aria-current': 'true' }), href: '#modeller/' + p.id, style: 'text-decoration:none' }, p.name)), el('a.btn.s' + (isC ? '.pri' : ''), { ...(isC && { 'aria-current': 'true' }), href: '#modeller/colab', style: 'text-decoration:none' }, 'Colab'), el('button.btn.s', { onclick: connect }, t('+ Provider bağla')));
  return el('.pad', {}, h1(t('Modeller')), tabs, el('.two', {}, isC ? await colabBox(added) : cur ? providerBox(cur, added, fn => { redraw = fn; }) : el('.box.in', { style: 'display:grid;gap:10px' }, el('h2', {}, t('İlk bağlantını kur')), el('p.mut', {}, t('Bulut API’leri, bilgisayarındaki Ollama ya da LM Studio, kendi sunucun.')), el('button.btn.pri', { style: 'justify-self:start', onclick: connect }, t('Provider bağla'))), el('div', { style: 'display:grid;gap:14px;align-content:start' }, roster, helper)));
}
function providerBox(p, added, onRedraw) {
  const list = el('ul.list', { tabIndex: 0, 'aria-label': t('{0} modelleri', p.name) }, el('li.li', {}, el('span.wait'), sr(t('Yükleniyor')))), find = el('input', { placeholder: t('Model ara'), 'aria-label': t('Model ara'), oninput: () => draw() }), think = el('input', { type: 'checkbox' }); let all = [];
  const draw = () => {
    const f = find.value.toLowerCase(), v = all.filter(m => f ? m.id.toLowerCase().includes(f) : m.chat).slice(0, 150);
    keepFocus(() => list.replaceChildren(...(v.length ? v.map(m => { const has = S.models.some(x => x.provider_id === p.id && x.model === m.id && x.opts.thinking === think.checked), b = el('button.btn.s', { 'data-f': 'add:' + m.id, ...(has && { 'aria-disabled': 'true' }) }, has ? t('Kadroda') : t('Ekle'), sr(' ' + m.id)); b.onclick = tryDo(async () => { if (has) return; await api('models', 'POST', { provider_id: p.id, model: m.id, opts: { thinking: think.checked } }); await added(m.id); }); return el('li.li', {}, el('span.grow.cut', { title: m.id }, m.id), b); }) : [el('li.li.mut', {}, t('Eşleşen model yok.'))])));
  };
  onRedraw(draw); think.onchange = draw;
  api(`providers/${p.id}/models`).then(m => { all = m; draw(); }, e => { list.replaceChildren(); fail(`${p.name}: ${e.message}`); });
  const rm = el('button.link.sm', {}, t('Bağlantıyı kaldır')); rm.onclick = tryDo(async () => { if (!rm.dataset.sure) { rm.dataset.sure = 1; rm.textContent = t('Emin misin? Modelleri de kadrodan çıkar'); say(rm.textContent); return; } await api('providers/' + p.id, 'DELETE'); location.hash = 'modeller'; go(); });
  return el('section.box', {}, el('.in', { style: 'display:grid;gap:10px' }, el('.row', {}, el('h2.grow', {}, p.name), rm), find, p.id === 'evren' && el('label.row.sm', {}, think, t('Thinking açık ekle'))), list);
}
function connect() {
  let sel = null;
  const have = new Set(S.providers.map(p => p.id)), find = el('input', { placeholder: t('Provider ara'), 'aria-label': t('Provider ara'), oninput: () => grid() }), local = el('div', { 'aria-live': 'polite' }), cloud = el('.tiles', { role: 'group', 'aria-label': t('Provider’lar') });
  const key = el('input', { type: 'password', autocomplete: 'off', 'aria-describedby': 'key-d' }), name = el('input', { placeholder: t('Örneğin: Ev sunucusu') }), url = el('input', { placeholder: '192.168.1.20:11434' }), ok = el('button.btn.pri', {}, t('Bağlan')), first = el('div', { style: 'display:grid;gap:12px' }), second = el('div', { style: 'display:grid;gap:12px' });
  const done = r => { d.close(); toast(t('{0} bağlandı, {1} model bulundu.', r.name, r.models.length) + (r.unchecked ? t(' Anahtar ilk soruda denenecek.') : '')); location.hash = 'modeller/' + r.id; go(); };
  const tile = (p, sub, click) => el('button.tile', { type: 'button', onclick: click }, el('b', {}, p.name), el('span.sm.mut', {}, sub));
  const grid = () => cloud.replaceChildren(...S.presets.filter(p => p.name.toLowerCase().includes(find.value.trim().toLowerCase())).map(p => tile(p, have.has(p.id) ? t('Bağlı') : '', () => step(p))));
  const step = p => {
    sel = p;
    second.replaceChildren(...(p.id ? [] : [el('p.mut.sm', {}, t('OpenAI uyumlu her adres olur: vLLM, Ollama, LM Studio, llama.cpp, LiteLLM. Ev ağındaki ya da Tailscale’deki sunucun http ile de çalışır.')), el('label.f', {}, t('Adres'), url), el('label.f', {}, t('Ad'), name)]),
      el('label.f', {}, p.id ? t('API anahtarı') : t('API anahtarı (varsa)'), key), el('p.sm.mut', { id: 'key-d' }, p.keys && [el('a.link', { href: p.keys, target: '_blank', rel: 'noreferrer' }, t('Anahtarı buradan al')), '. '], t('Yalnızca bu bilgisayarda saklanır.')),
      el('.row', {}, ok, el('button.btn', { type: 'button', onclick: () => { swap(first); find.focus(); } }, t('Geri'))));
    d.querySelector('h2').textContent = p.id ? p.name : t('Kendi sunucun'); swap(second); (p.id ? key : url).focus();
  };
  const swap = v => { if (v === first) d.querySelector('h2').textContent = t('Provider bağla'); first.hidden = v !== first; second.hidden = v !== second; first.style.display = v === first ? 'grid' : 'none'; second.style.display = v === second ? 'grid' : 'none'; };
  first.append(local, find, cloud, el('.row', {}, el('button.btn', { type: 'button', onclick: () => step({ name: '' }) }, t('Kendi sunucunu bağla')), el('button.btn', { type: 'button', onclick: () => d.close() }, t('Kapat'))));
  local.append(el('p.mut.sm', {}, t('Bu bilgisayarda çalışan modeller aranıyor')));
  const d = dialog(t('Provider bağla'), first, second); d.style.width = 'min(620px,94vw)'; swap(first); grid();
  api('local').then(v => local.replaceChildren(v.length ? el('div', { style: 'display:grid;gap:6px' }, el('h3', {}, t('Bu bilgisayarda çalışıyor')), el('.tiles', {}, v.map(p => tile(p, have.has(p.id) ? t('Bağlı') : p.count == null ? t('Anahtar istiyor') : t('{0} model', p.count), tryDo(async () => p.count == null ? step(p) : done(await api('providers', 'POST', { id: p.id }))))))) : el('p.mut.sm', {}, t('Bu bilgisayarda açık bir model programı yok. Ollama, LM Studio, Jan, vLLM, llama.cpp ya da KoboldCpp açıksa burada kendiliğinden çıkar.'))), () => local.replaceChildren());
  ok.onclick = busy(ok, t('Deneniyor'), async () => { const r = await api('providers', 'POST', { id: sel.id, key: key.value, name: name.value, base_url: url.value }); key.value = ''; done(r); });
}
async function colabBox(added) {
  const c = await api('colab'), repo = el('input', { placeholder: 'BILGEM-AI/Bilge-9B-base' }), quant = el('select', {}, el('option', { value: '4bit' }, t('4-bit, T4’e sığar')), el('option', { value: 'none' }, t('Kapalı, büyük GPU ister'))), rep = el('input', { type: 'number', min: 1, max: 2, step: .05, value: 1 }), base = el('input', { type: 'checkbox' }), gpu = el('select', { style: 'width:auto', 'aria-label': 'GPU' }, ['T4', 'L4', 'A100', 'H100'].map(g => el('option', {}, g))), live = el('p.sm.mut', { role: 'status' }), log = el('pre.sm.mut', { style: 'white-space:pre-wrap;max-height:110px;overflow:auto;font:12px Mono' });
  repo.oninput = () => { base.checked = /base/i.test(repo.value); };
  const start = el('button.btn.pri', {}, t('GPU’yu başlat')), stop = el('button.btn', {}, t('GPU’yu kapat')), add = el('button.btn', {}, t('Kadroya ekle'));
  start.onclick = busy(start, t('Açılıyor'), async () => { await api('colab/start', 'POST', { gpu: gpu.value }); toast(t('GPU hazır')); go(); });
  stop.onclick = busy(stop, t('Kapanıyor'), async () => { await api('colab/stop', 'POST'); go(); });
  add.onclick = busy(add, t('Ekleniyor'), async () => { await api('models', 'POST', { provider_id: 'colab', model: repo.value, opts: { quant: quant.value, rep: +rep.value, base: base.checked } }); await added(repo.value); repo.value = ''; });
  const show = x => { const now = x.busy || (x.gpu ? t('{0} açık.', x.gpu) + ' ' + (x.loaded ? t('{0} yüklü, {1} GB.', x.loaded.repo, nf(x.loaded.vram || 0, 1)) : t('Model ilk koşuda yüklenecek.')) : t('GPU kapalı.')); if (live.textContent !== now) live.textContent = now; log.textContent = x.busy ? x.log.slice(-5).join('\n') : ''; };
  show(c); const timer = setInterval(() => api('colab').then(show, () => { }), 2000), prev = leave; leave = () => { prev?.(); clearInterval(timer); };
  const gap = 'display:grid;gap:11px';
  return el('section.box.in', { style: gap }, el('h2', {}, 'Colab GPU'), !c.installed ? el('div', { style: gap }, el('p', {}, t('Google’ın resmi Colab aracı bu bilgisayarda kurulu değil. Terminale şunu yaz:')), el('code', {}, 'uv tool install google-colab-cli')) : [el('p.mut.sm', {}, t('Hugging Face’teki açık modelleri kendi Colab hesabında çalıştırır. İlk kullanımda Google girişi gerekir. Bilge gibi gated modeller için Hugging Face’i de bağla, token’ın o GPU’ya gönderilir. GPU açık kaldıkça kotandan düşer, işin bitince kapat.')),
    el('.row.wrap', {}, c.gpu ? stop : [gpu, start], c.mac && !c.gpu && el('button.btn', { onclick: tryDo(async () => { await api('colab/login', 'POST'); toast(t('Terminal açıldı. Oradaki bağlantıyla giriş yapıp kodu yapıştır.')); }) }, t('Google ile giriş'))), live, log,
    el('h3', {}, t('Colab modeli ekle')), el('label.f', {}, t('Hugging Face modeli'), repo), el('.two', {}, el('label.f', {}, t('Quantization'), quant), el('label.f', {}, t('Repetition penalty'), rep)), el('label.row.sm', {}, base, t('Base model, chat template kullanma')), el('.row', {}, add)]);
}
(async () => {
  document.documentElement.lang = LANG;
  langs = await api('languages');
  if (LANG !== 'tr') DICT = await (await fetch(`/lang/${LANG}.json`)).json().catch(() => ({}));
  $('#lang').append(...Object.entries(langs).map(([k, name]) => el('button' + (k === LANG ? '.on' : ''), { lang: k, 'aria-pressed': k === LANG, onclick() { mem.set('lang', k); mem.set('qlang', k); location.reload(); } }, name)));
  $('nav').setAttribute('aria-label', t('Ana menü')); $('#lang').setAttribute('aria-label', t('Dil'));
  $('#skip').textContent = t('İçeriğe geç'); $('#skip').onclick = e => { e.preventDefault(); ($('#page h1') || $('#page')).focus(); };
  addEventListener('hashchange', go); go();
})();

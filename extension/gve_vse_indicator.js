// ===== ГВЭ-помощник: ВСЭ, шаг 3: форма «Добавление показателя» (шкуры, камус) =====
// По кнопке в панели выбирает показатель, подставляет фактическое значение, результат и заключение.
// Нормативное значение берётся из справочного блока на странице (только чтение текста).
// Форму расширение не отправляет: проверяет и сохраняет человек.
(function () {
  const params = new URLSearchParams(location.search);
  if ((params.get('_action') || '') !== 'addExpertiseIndexForm') return;

  const WANT = 'органолептическое исследование шкур';
  const RESULT = 'соответствует нд';
  const CONCLUSION = 'Для хранения и реализации';
  const KINDS = ['шкур', 'камус'];

  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const clean = s => String(s == null ? '' : s).replace(/\s+/g, ' ').trim();
  const low = s => clean(s).toLowerCase().replace(/ё/g, 'е');
  const store = keys => new Promise(r => chrome.storage.local.get(keys, r));

  function labelValue(start) {
    for (const td of document.querySelectorAll('td.label')) {
      if (low(td.textContent).startsWith(start)) { const v = td.nextElementSibling; return v ? clean(v.textContent) : ''; }
    }
    return '';
  }

  function setField(el, value) {
    const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : el.tagName === 'SELECT' ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
    const descriptor = Object.getOwnPropertyDescriptor(proto, 'value');
    if (descriptor && descriptor.set) descriptor.set.call(el, value);
    else el.value = value;
    el.dispatchEvent(new Event('input', {bubbles: true}));
    el.dispatchEvent(new Event('change', {bubbles: true}));
    el.dispatchEvent(new Event('blur', {bubbles: true}));
  }

  // Справочный блок «Нормативное значение»: подпись и соседняя ячейка с текстом
  function normative() {
    const scope = q('#indexPart') || document;
    for (const td of scope.querySelectorAll('td')) {
      const text = low(td.textContent);
      if (text.length < 40 && text.startsWith('нормативное значение') && td.nextElementSibling) {
        const value = clean(td.nextElementSibling.textContent);
        if (value) return value;
      }
    }
    return '';
  }

  async function fill(say) {
    const name = labelValue('наименование продукции');
    if (!KINDS.some(k => low(name).includes(k))) { say('error', 'Продукция «' + name + '»: правило задано только для шкур и камуса.'); return false; }
    say('info', 'Продукция: ' + name);

    const sel = q('#index');
    if (!sel) { say('error', 'Список «Показатель» не найден.'); return false; }
    const ready = await waitFor(() => sel.options.length > 1, 8000);
    if (!ready) { say('error', 'Список показателей не загрузился.'); return false; }
    const hits = Array.from(sel.options).filter(o => low(o.textContent).includes(WANT));
    if (hits.length !== 1) {
      say('error', hits.length ? 'Подходит несколько показателей: ' + hits.map(o => clean(o.textContent)).join('; ') : 'В списке нет показателя «органолептическое исследование шкур».');
      return false;
    }
    setField(sel, hits[0].value);
    say('ok', 'Показатель: ' + clean(hits[0].textContent));

    const text = await waitFor(() => normative(), 8000);
    if (!text) { say('error', 'Блок «Нормативное значение» не найден или пустой. Ничего не подставлено.'); return false; }
    const fact = await waitFor(() => q('textarea[name="factValue"]'), 5000);
    const concl = q('textarea[name="conclusion"]');
    const res = q('#result');
    if (!fact || !concl || !res) { say('error', 'Поля «Фактическое значение», «Результат» или «Заключение» не найдены.'); return false; }
    const resHits = Array.from(res.options).filter(o => low(o.textContent) === RESULT);
    if (resHits.length !== 1) { say('error', 'В списке «Результат» нет единственного пункта «Соответствует НД».'); return false; }

    setField(fact, text);
    setField(res, resHits[0].value);
    setField(concl, CONCLUSION);

    const okFact = low(fact.value) === low(text);
    const okRes = res.value === resHits[0].value;
    const okConcl = clean(concl.value) === CONCLUSION;
    say(okFact ? 'ok' : 'error', 'Фактическое значение: ' + clean(fact.value));
    say(okRes ? 'ok' : 'error', 'Результат: ' + clean(resHits[0].textContent));
    say(okConcl ? 'ok' : 'error', 'Заключение: ' + clean(concl.value));
    say('info', 'Проверьте значения и нажмите «Сохранить» сами.');
    return okFact && okRes && okConcl;
  }

  async function init() {
    const root = mhPanel('ГВЭ-помощник: показатель', 400, `<div class='row' id='info'></div><div class='row'><button id='go'>Заполнить показатель</button></div><div class='row' id='out'></div>`);
    const $ = id => root.getElementById(id);
    const pick = (await store(['gve_vse_pick'])).gve_vse_pick;
    if (pick && pick.item) $('info').innerHTML = `<div class='line'>Позиция <b>${pick.index + 1} из ${pick.total}</b>: ${esc(pick.item.title)}</div>`;
    $('go').onclick = async () => {
      const lines = [];
      const say = (cls, text) => { lines.push(`<div class='line ${cls}'>${esc(text)}</div>`); $('out').innerHTML = lines.join(''); };
      $('go').disabled = true;
      try { await fill(say); } catch (e) { say('error', 'Ошибка: ' + (e && e.message ? e.message : e)); }
      $('go').disabled = false;
    };
  }

  waitFor(() => q('form[name="expertiseIndexAddForm"]'), 15000).then(found => { if (found) init(); });
})();

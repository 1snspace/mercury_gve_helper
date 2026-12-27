// ===== ГВЭ-помощник: ВСЭ, шаг 3: форма «Добавление показателя» (все позиции очереди) =====
// Правило берётся из позиции, которую панель журнала запомнила в chrome.storage (gve_vse_pick): показатель, факт, результат, заключение.
// Тексты лежат в «Правилах» сервиса (app/gve_rules.py), здесь ничего не зашито. Пустой «факт» значит: взять текст из блока «Нормативное значение».
// Заполнение — по кнопке в панели. Форму расширение не отправляет: проверяет и сохраняет человек.
(function () {
  const params = new URLSearchParams(location.search);
  if ((params.get('_action') || '') !== 'addExpertiseIndexForm') return;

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

  function shown() {
    const part = q('#additionPart');
    return part && part.style.display !== 'none';
  }

  async function fill(say, item) {
    const want = low(item.indicator);
    const wantResult = low(item.result);
    const conclusion = clean(item.conclusion);
    if (!want || !wantResult || !conclusion) { say('error', 'В правиле позиции не заданы показатель, результат или заключение. Ничего не подставлено.'); return false; }

    const name = labelValue('наименование продукции');
    const words = ((item.search && item.search.page_any) || []).map(low);
    if (!words.length) { say('error', 'В позиции нет слов для сверки продукции. Найдите запись заново кнопкой «Найти запись». Ничего не подставлено.'); return false; }
    if (!words.some(w => low(name).includes(w))) {
      say('error', 'Продукция «' + name + '» не подходит к выбранной позиции «' + item.title + '» (нужно одно из слов: ' + words.join(', ') + '). Ничего не подставлено.');
      return false;
    }
    say('info', 'Продукция: ' + name);

    const sel = q('#index');
    if (!sel) { say('error', 'Список «Показатель» не найден.'); return false; }
    const ready = await waitFor(() => sel.options.length > 1, 8000);
    if (!ready) { say('error', 'Список показателей не загрузился.'); return false; }
    const hits = Array.from(sel.options).filter(o => low(o.textContent).includes(want));
    if (hits.length !== 1) {
      say('error', hits.length ? 'Подходит несколько показателей: ' + hits.map(o => clean(o.textContent)).join('; ') : 'В списке нет показателя «' + item.indicator + '».');
      return false;
    }
    setField(sel, hits[0].value);
    say('ok', 'Показатель: ' + clean(hits[0].textContent));

    const open = await waitFor(() => shown(), 8000);
    if (!open) { say('error', 'Поля показателя не открылись. Ничего не подставлено.'); return false; }

    let text = clean(item.fact);
    if (item.fact_from_norm || !text) {
      text = await waitFor(() => normative(), 8000);
      if (!text) { say('error', 'Блок «Нормативное значение» не найден или пустой. Ничего не подставлено.'); return false; }
    }

    const fact = q('textarea[name="factValue"]');
    const concl = q('textarea[name="conclusion"]');
    const res = q('#result');
    if (!fact || !concl || !res) { say('error', 'Поля «Фактическое значение», «Результат» или «Заключение» не найдены.'); return false; }
    const resHits = Array.from(res.options).filter(o => low(o.textContent) === wantResult);
    if (resHits.length !== 1) { say('error', 'В списке «Результат» нет единственного пункта «' + item.result + '».'); return false; }

    setField(fact, text);
    setField(res, resHits[0].value);
    setField(concl, conclusion);

    const okFact = low(fact.value) === low(text);
    const okRes = res.value === resHits[0].value;
    const okConcl = clean(concl.value) === conclusion;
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
    if (!pick || !pick.item) {
      $('info').innerHTML = `<div class='line warn'>Позиция не выбрана. Откройте «Журнал продукции», найдите запись кнопкой «Найти запись» и пройдите по ссылкам до этой формы.</div>`;
      $('go').disabled = true;
      return;
    }
    const item = pick.item;
    $('info').innerHTML = `<div class='line'>Позиция <b>${pick.index + 1} из ${pick.total}</b>: ${esc(item.title)}</div>
      <div class='line'>Показатель: ${esc(item.indicator)}</div>
      <div class='line'>Результат: ${esc(item.result)}</div>
      <div class='line'>Заключение: ${esc(item.conclusion)}</div>`;
    $('go').onclick = async () => {
      const lines = [];
      const say = (cls, text) => { lines.push(`<div class='line ${cls}'>${esc(text)}</div>`); $('out').innerHTML = lines.join(''); };
      $('go').disabled = true;
      try { await fill(say, item); } catch (e) { say('error', 'Ошибка: ' + (e && e.message ? e.message : e)); }
      $('go').disabled = false;
    };
  }

  waitFor(() => q('form[name="expertiseIndexAddForm"]'), 15000).then(found => { if (found) init(); });
})();

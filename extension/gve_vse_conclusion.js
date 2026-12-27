// ===== ГВЭ-помощник: ВСЭ, шаг 4: окно «Заключение по результатам ВСЭ» =====
// Работает на странице showVetSanExpertiseForm (просмотр сведений о ветсанэкспертизе). Окно «Заключение» открывает человек кнопкой «Заключение».
// Решение и предназначение берутся из позиции, которую панель журнала запомнила в chrome.storage (gve_vse_pick, блок expertise).
// Тексты лежат в сервисе (app/gve_expertise.py или rules.json), здесь ничего не зашито. Предназначение ищется по ТОЧНОМУ тексту варианта.
// Расширение ничего не сохраняет и никуда не переходит: «Сохранить» нажимает человек.
(function () {
  const params = new URLSearchParams(location.search);
  if ((params.get('_action') || '') !== 'showVetSanExpertiseForm') return;

  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const clean = s => String(s == null ? '' : s).replace(/\s+/g, ' ').trim();
  const low = s => clean(s).toLowerCase().replace(/ё/g, 'е');
  const store = keys => new Promise(r => chrome.storage.local.get(keys, r));
  const visible = el => !!el && el.offsetParent !== null;

  function labelValue(start) {
    for (const td of document.querySelectorAll('td.label')) {
      if (low(td.textContent).startsWith(start)) { const v = td.nextElementSibling; return v ? clean(v.textContent) : ''; }
    }
    return '';
  }

  function fire(el) {
    el.dispatchEvent(new Event('input', {bubbles: true}));
    el.dispatchEvent(new Event('change', {bubbles: true}));
  }

  async function fill(say, item) {
    const ex = item.expertise;
    if (!ex || !ex.status_value || !clean(ex.intended_use)) { say('error', 'В правиле позиции не заданы решение или предназначение. Ничего не выбрано.'); return false; }

    const name = labelValue('наименование продукции');
    const words = ((item.search && item.search.name_has) || []).map(low);
    if (!words.length || !words.every(w => low(name).includes(w))) {
      say('error', 'Продукция «' + name + '» не подходит к выбранной позиции «' + item.title + '» (нужны слова: ' + words.join(', ') + '). Ничего не выбрано.');
      return false;
    }
    say('info', 'Продукция: ' + name);

    const form = q('#expertiseConclusionForm');
    if (!form || !visible(form)) { say('error', 'Окно «Заключение по результатам ВСЭ» не открыто. Нажмите кнопку «Заключение» на странице и повторите.'); return false; }

    const radio = form.querySelector('input[name="expertiseStatus"][value="' + ex.status_value + '"]');
    const sel = form.querySelector('#intended-use');
    if (!radio || !sel) { say('error', 'Переключатель решения или список «Предназначение» не найдены.'); return false; }
    const ready = await waitFor(() => sel.options.length > 1, 8000);
    if (!ready) { say('error', 'Список «Предназначение» не загрузился.'); return false; }

    const want = low(ex.intended_use);
    const hits = Array.from(sel.options).filter(o => low(o.textContent) === want);
    if (hits.length !== 1) {
      say('error', (hits.length ? 'Подходит несколько вариантов' : 'В списке нет варианта «' + ex.intended_use + '»') + '. Варианты для этой продукции: ' + Array.from(sel.options).map(o => clean(o.textContent)).filter(Boolean).join(' | '));
      return false;
    }

    radio.checked = true;
    fire(radio);
    sel.value = hits[0].value;
    fire(sel);

    const okStatus = radio.checked;
    const okUse = sel.value === hits[0].value;
    say(okStatus ? 'ok' : 'error', 'Заключение: ' + clean(ex.status));
    say(okUse ? 'ok' : 'error', 'Предназначение: ' + clean(hits[0].textContent));
    say('info', 'Проверьте значения и нажмите «Сохранить» сами.');
    return okStatus && okUse;
  }

  async function init() {
    const root = mhPanel('ГВЭ-помощник: заключение ВСЭ', 400, "<div class='row' id='info'></div><div class='row'><button id='go'>Заполнить заключение</button></div><div class='row' id='out'></div>");
    const $ = id => root.getElementById(id);
    const pick = (await store(['gve_vse_pick'])).gve_vse_pick;
    if (!pick || !pick.item) {
      $('info').innerHTML = "<div class='line warn'>Позиция не выбрана. Откройте «Журнал продукции», найдите запись кнопкой «Найти запись» и пройдите по ссылкам до этой страницы.</div>";
      $('go').disabled = true;
      return;
    }
    const item = pick.item;
    const ex = item.expertise || {};
    $('info').innerHTML = `<div class='line'>Позиция <b>${pick.index + 1} из ${pick.total}</b>: ${esc(item.title)}</div>
      <div class='line'>Решение: ${esc(ex.status)}</div>
      <div class='line'>Предназначение: ${esc(ex.intended_use)}</div>
      <div class='line'>Сначала нажмите на странице «Заключение», потом «Заполнить заключение».</div>`;
    $('go').onclick = async () => {
      const lines = [];
      const say = (cls, text) => { lines.push(`<div class='line ${cls}'>${esc(text)}</div>`); $('out').innerHTML = lines.join(''); };
      $('go').disabled = true;
      try { await fill(say, item); } catch (e) { say('error', 'Ошибка: ' + (e && e.message ? e.message : e)); }
      $('go').disabled = false;
    };
  }

  waitFor(() => q('form[name="expertiseShowForm"]'), 15000).then(found => { if (found) init(); });
})();

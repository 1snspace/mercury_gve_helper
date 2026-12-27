// ===== ГВЭ-помощник: ВСЭ, шаг 3б: страница «Просмотр информации о исследовании показателя» =====
// После сохранения показателя страница только показывает сохранённые значения. Расширение сверяет их с правилом выбранной позиции
// и, если всё совпало, один раз нажимает единственную кнопку «Отмена» (возврат к ветсанэкспертизе).
// «Редактировать» и «Удалить» на этой странице не трогаем. При любом несовпадении ничего не нажимает, а сообщает об ошибке.
// Страницу определяем по форме expertiseIndexShowForm, а не по адресу.
(function () {
  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const clean = s => String(s == null ? '' : s).replace(/\s+/g, ' ').trim();
  const low = s => clean(s).toLowerCase().replace(/ё/g, 'е');
  const store = keys => new Promise(r => chrome.storage.local.get(keys, r));

  function labelValue(label) {
    for (const td of document.querySelectorAll('td.label')) {
      if (low(td.textContent) === label) { const v = td.nextElementSibling; return v ? clean(v.textContent) : ''; }
    }
    return '';
  }

  function cancelButton(form) {
    const hits = Array.from(form.querySelectorAll('button.negative')).filter(b => low(b.textContent) === 'отмена');
    return hits.length === 1 ? hits[0] : null;
  }

  function problems(item) {
    const bad = [];
    const name = low(labelValue('наименование продукции:'));
    const words = ((item.search && item.search.page_any) || []).map(low);
    if (!words.length) bad.push('в позиции нет слов для сверки продукции, найдите запись заново кнопкой «Найти запись»');
    else if (!words.some(w => name.includes(w))) bad.push('продукция «' + name + '» не подходит к позиции «' + item.title + '»');
    const indicator = low(labelValue('показатель:'));
    if (!indicator || !indicator.includes(low(item.indicator))) bad.push('показатель «' + indicator + '», ожидался «' + item.indicator + '»');
    const fact = low(labelValue('фактическое значение:'));
    const wantFact = (item.fact_from_norm || !clean(item.fact)) ? low(labelValue('нормативное значение:')) : low(item.fact);
    if (!fact || fact !== wantFact) bad.push('фактическое значение не совпадает с правилом');
    if (low(labelValue('результат:')) !== low(item.result)) bad.push('результат «' + labelValue('результат:') + '», ожидался «' + item.result + '»');
    if (low(labelValue('заключение:')) !== low(item.conclusion)) bad.push('заключение «' + labelValue('заключение:') + '», ожидалось «' + item.conclusion + '»');
    return bad;
  }

  async function init() {
    const root = mhPanel('ГВЭ-помощник: показатель сохранён', 400, "<div class='row' id='out'></div>");
    const out = root.getElementById('out');
    const lines = [];
    const say = (cls, text) => { lines.push(`<div class='line ${cls}'>${esc(text)}</div>`); out.innerHTML = lines.join(''); };
    const pick = (await store(['gve_vse_pick'])).gve_vse_pick;
    const form = q('form[name="expertiseIndexShowForm"]');
    if (!pick || !pick.item) { say('warn', 'Позиция не выбрана, сверять нечего. «Отмена» не нажата.'); return; }
    const bad = problems(pick.item);
    if (bad.length) {
      bad.forEach(b => say('error', 'Не совпало: ' + b));
      say('error', '«Отмена» не нажата. Проверьте страницу вручную.');
      return;
    }
    const cancel = cancelButton(form);
    if (!cancel) { say('error', 'Единственная кнопка «Отмена» не найдена. Ничего не нажато.'); return; }
    say('ok', 'Показатель сохранён верно: всё совпало с правилом позиции «' + pick.item.title + '».');
    say('info', 'Нажимаю «Отмена», чтобы вернуться к ветсанэкспертизе.');
    setTimeout(() => cancel.click(), 1200);
  }

  waitFor(() => q('form[name="expertiseIndexShowForm"]'), 15000).then(found => { if (found) init(); });
})();

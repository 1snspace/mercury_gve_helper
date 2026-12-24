// ===== Меркурий-помощник: работа с транзакцией (не с шаблоном) =====
// 1) «Убрать лишнее» — удаляет строки вырабатываемой продукции, которых нет в акте.
// 2) «Заполнить карточки» — открывает карточки строк по очереди, заполняет по акту, проверяет и сохраняет.
// Шаблоны не меняем: на странице шаблона кнопок нет. Транзакцию не оформляем: «Оформить» нажимает человек.
// Использует общие функции content.js: q, ask, sleep, waitFor, loadMhState, MH.

const MH_DEL_KEY = "mh_del_queue";     // очередь удаления
const MH_FILL_KEY = "mh_fill_queue";   // очередь заполнения карточек
const MH_SAVED_KEY = "mh_card_saved";  // номер карточки, в которой нажали «Сохранить»
const MH_RAW_KEY = "mh_raw_plan";      // добавление сырья (живые животные)
const MH_RAWF_KEY = "mh_raw_freeze";   // добавление сырья для заморозки
const mhLoad = k => { try { return JSON.parse(sessionStorage.getItem(k) || "null"); } catch (e) { return null; } };
const mhSave = (k, o) => sessionStorage.setItem(k, JSON.stringify(o));
const mhClear = k => sessionStorage.removeItem(k);
const mhEsc = s => String(s == null ? "" : s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const mhClean = t => String(t || "").replace(/\s+/g, " ").trim();
const mhFmt = v => (v == null || isNaN(v)) ? "" : String(Math.round(v * 1000) / 1000).replace(".", ",");
const mhFindPanel = (needId, titleRe) => {
  for (const el of document.body.children) {
    const r = el.shadowRoot;
    if (r && r.getElementById(needId) && titleRe.test((r.getElementById("head") || {}).textContent || "")) return r;
  }
  return null;
};


// ---- Сырьё: сопоставление владельца и выбор записи журнала ----
const mhNormName = s => String(s || "").toLowerCase().replace(/ё/g, "е").replace(/[«»"']/g, " ").replace(/\s+/g, " ").trim();
// 2 — владелец совпал (фамилия и инициалы), 1 — совпала только фамилия (не используется), 0 — нет
function mhOwnerMatch(actOwner, rowOwner) {
  const a = mhNormName(actOwner), r = mhNormName(String(rowOwner || "").replace(/\s*\([^)]*\)\s*$/, ""));
  if (!a || !r) return 0;
  if (a === r) return 2;
  const at = a.split(" "), rt = r.split(" ");
  const person = /^[а-я-]+$/.test(at[0]) && at.length > 1 && at.slice(1).every(t => /^[а-я]\.?([а-я]\.?)?$/.test(t));
  if (person) {
    if (at[0] !== rt[0]) return 0;
    const ai = at.slice(1).join("").replace(/[.\s]/g, "");
    const ri = rt.slice(1, 3).map(t => t[0] || "").join("");
    if (!ri) return 1;
    return (ai.startsWith(ri) || ri.startsWith(ai)) ? 2 : 0;
  }
  return (r.includes(a) || a.includes(r)) ? 2 : 0;
}
function mhPickRaw(rows, heads, owner) {
  const live = rows.filter(r => r.left != null);
  let pool = live;
  if (owner) {
    pool = live.filter(r => mhOwnerMatch(owner, r.owner) > 0);
    const strong = pool.filter(r => mhOwnerMatch(owner, r.owner) === 2);
    if (strong.length) pool = strong;
  }
  const exact = pool.filter(r => r.left === heads);
  if (exact.length === 1) return {pool, auto: exact[0], why: "остаток точно равен числу голов по акту"};
  if (exact.length > 1) return {pool, auto: null, why: "несколько записей с таким остатком, выберите нужную"};
  const more = pool.filter(r => r.left > heads).sort((x, y) => x.left - y.left);
  if (more.length && (more.length === 1 || more[0].left < more[1].left))
    return {pool, auto: more[0], why: `в записи осталось ${more[0].left} голов, впишу ${heads}`};
  if (more.length) return {pool, auto: null, why: "несколько записей с подходящим остатком, выберите нужную"};
  return {pool, auto: null, why: pool.length ? "ни в одной записи владельца нет нужного числа голов" : "записей этого владельца не найдено"};
}


// ---- Поиск записей журнала на странице добавления сырья (без клика по «лупе») ----
// Ссылка-лупа — javascript:, из расширения она не срабатывает. Вместо неё нажимаем обычную кнопку «Найти»
// в блоке расширенного поиска (у неё обычный onclick, как у строк списка).
const MH_LIST = "#realTrafficVUAjaxListForm table.innerFormWide";
async function mhRunSearch(o) {
  const radio = q(`#realTrafficFindForm input[name="perishable"][value="${o.perishable}"]`);
  if (!radio) throw new Error("не нашёл переключатель типа продукции");
  radio.click();
  const tpl = q('#realTrafficFindForm input[name="realTrafficVUTemplate"]');
  if (tpl) setVal(tpl, o.keyword || "");
  const d1 = q("#productionDateId"), d2 = q("#productionDateToId");
  if (d1 && d2) { setVal(d1, o.date || ""); setVal(d2, o.date || ""); }
  const before = q(MH_LIST);
  const fresh = () => { const t = q(MH_LIST); return t && t !== before ? t : null; };
  const go = q("#findFormRealTrafficVUBlock button.positive");
  if (go) go.click();
  let tbl = await waitFor(fresh, 5000);
  if (!tbl) { runInPage("try { findRealTrafficVU(); } catch (e) {}"); tbl = await waitFor(fresh, 4000); }
  if (!tbl) {
    const loupe = [...document.querySelectorAll("#realTrafficFindForm a")].find(a => /findRealTrafficVU/.test(a.getAttribute("href") || ""));
    if (loupe) { loupe.click(); tbl = await waitFor(fresh, 6000); }
  }
  if (!tbl) throw new Error("список записей не обновился");
  await mhEnsure100(tbl);
  return (await mhRawStableTable(() => q(MH_LIST), {expectDate: o.date || ""})) || tbl;
}
async function mhEnsure100(tbl) {
  const sel = q("#rows");
  if (sel && sel.value !== "100") {
    sel.value = "100";
    sel.dispatchEvent(new Event("change", {bubbles: true}));
    const t = await waitFor(() => { const x = q(MH_LIST); return x && x !== tbl ? x : null; }, 8000);
    if (t) return t;
  }
  return tbl;
}
async function mhNextPage(tbl) {
  const b = [...document.querySelectorAll("#pageNavBlock button")].find(x => /goToNextPage/.test(x.getAttribute("onclick") || "") && !x.disabled);
  if (!b) return null;
  b.click();
  return waitFor(() => { const x = q(MH_LIST); return x && x !== tbl ? x : null; }, 10000);
}
// ---- Память использованных записей журнала ----
// Если подходило несколько записей с одинаковым весом и одна из них пошла в дело (сохранена в сырье целиком),
// её номер запоминается. При заполнении других транзакций такие записи исключаются из подбора,
// и выбирается оставшаяся — без остановки на выборе.
const MH_USED_KEY = "mh_raw_used";
const MH_USED_DAYS = 45;
function mhUsed() {
  let o = {};
  try { o = JSON.parse(localStorage.getItem(MH_USED_KEY) || "{}") || {}; } catch (e) { o = {}; }
  const lim = Date.now() - MH_USED_DAYS * 86400000;
  Object.keys(o).forEach(k => { if ((o[k].t || 0) < lim) delete o[k]; });
  return o;
}
function mhMarkUsed(p) {
  if (!p || p.id == null || !(p.take >= p.left - 0.05)) return;    // частично взятую запись не исключаем: в ней ещё есть остаток
  const o = mhUsed();
  o[String(p.id)] = {t: Date.now(), w: p.take};
  const keep = Object.keys(o).sort((a, b) => o[b].t - o[a].t).slice(0, 500), out = {};
  keep.forEach(k => { out[k] = o[k]; });
  try { localStorage.setItem(MH_USED_KEY, JSON.stringify(out)); } catch (e) {}
}
const mhForgetUsed = () => { try { localStorage.removeItem(MH_USED_KEY); } catch (e) {} };
const MH_KEYWORD = {carcass: "оленин", trim: "обрез", tongue: "язык", heart: "сердц", liver: "печен", kidney: "почк", valve: "клапан",
  kaltyk: "калтык", head: "голов", hide: "шкур", kamus: "камус", hoof: "копыт", waste: "отход", nonfood_sub: "субпродукты оленьи непищевые"};

// ================= Страница ТРАНЗАКЦИИ =================
(function () {
  const h4s = [...document.querySelectorAll("h4.fieldSetTitle")];
  const hProd = h4s.find(h => mhClean(h.textContent).includes("Вырабатываемая продукция"));
  const hRaw = h4s.find(h => mhClean(h.textContent).includes("Сырье"));
  if (!hProd || !hRaw || document.querySelector("#productNameList")) return;
  const pageTitle = mhClean((document.querySelector(".doc-header h1") || {}).textContent);
  const tplFlag = q('input[name="template"]');
  if (/шаблон/i.test(pageTitle) || (tplFlag && tplFlag.value === "true")) return;   // шаблон не трогаем

  const toNum = s => parseFloat(String(s).replace(/[\s\u00a0]/g, "").replace(",", "."));
  const LINE = /^(.+?)\s+-\s+(\d[\d\s\u00a0]*(?:[.,]\d+)?)\s*(кг|шт)\.?$/i;

  function lineFromCell(text, delAttr, editHref) {
    const m = mhClean(text).match(LINE);
    if (!m) return null;
    let delUrl = null, pk = null, editUrl = null;
    const u = (delAttr || "").match(/(operatorui\?[^'"\s]*_action=removeProducedProduction[^'"\s]*)/);
    if (u) delUrl = u[1].replace(/&amp;/g, "&");
    const p = (delUrl || "").match(/traffic\.pk=(\d+)/) || (editHref || "").match(/trafficPk=(\d+)/);
    if (p) pk = p[1];
    if (editHref) { try { editUrl = new URL(editHref, location.href).href; } catch (e) {} }
    return {name: m[1], volume: toNum(m[2]), unit: m[3].toLowerCase(), pk, delUrl, editUrl};
  }
  function readLines() {
    const lines = [];
    const tbl = hProd.nextElementSibling;
    if (!tbl) return lines;
    for (const td of tbl.querySelectorAll("td")) {
      if (td.querySelector("table")) continue;
      const first = (td.innerText || "").split("\n").map(mhClean).find(x => x);
      if (!first) continue;
      const del = td.querySelector('a[onclick*="removeProducedProduction"], a[href*="removeProducedProduction"]');
      const edit = td.querySelector('a[href*="modifyRealTrafficVUForm"]') || td.querySelector('a[href*="trafficPk="]');
      const ln = lineFromCell(first, del && (del.getAttribute("onclick") || del.getAttribute("href")), edit && edit.getAttribute("href"));
      if (ln) lines.push(ln);
    }
    return lines;
  }
  function enterprise() {
    const ea = [...document.querySelectorAll("a")].find(a => /showEnterpriseAjax/.test(a.getAttribute("href") || ""));
    return ea ? ea.textContent.trim() : "";
  }
  const txPk = () => { const e = q('input[name="transactionPk"]'); return e ? e.value : ""; };

  async function init() {
    let root = mhFindPanel("check", /шаблон/);
    for (let i = 0; !root && i < 20; i++) { await sleep(250); root = mhFindPanel("check", /шаблон/); }
    if (!root) return;
    const $ = id => root.getElementById(id);
    const checkBtn = $("check"), bodyEl = $("body");
    root.appendChild(Object.assign(document.createElement("style"), {textContent:
      ".xl{font-size:12px;line-height:1.25;margin:2px 0}.xl input{margin:0 4px 0 0;vertical-align:middle}.xl small{color:#888}" +
      ".xhead{font-size:12px;margin:2px 0 4px}"}));
    checkBtn.insertAdjacentHTML("afterend", ' <button id="xfind">Убрать лишнее</button> <button id="xfillall">Заполнить карточки</button> <button id="xraw">Добавить сырьё</button> <button id="xrawf">Сырьё для заморозки</button>');
    bodyEl.insertAdjacentHTML("beforebegin", '<div class="row" id="xbox" style="display:none"></div>');
    const box = $("xbox");
    let last = null;

    const show = on => { box.style.display = on ? "" : "none"; bodyEl.style.display = on ? "none" : ""; };
    checkBtn.addEventListener("click", () => show(false));
    const say = (html, cls) => { box.innerHTML = `<div class="xhead ${cls || "info"}">${html}</div>`; show(true); };

    // ---------- «Убрать лишнее» ----------
    function render(lines, res) {
      let h = `<div class="xhead info">${mhEsc(res.label)} · ${res.frozen ? "заморозка" : "свежее"} · строк: ${lines.length}</div>`;
      if (!res.extras.length) {
        h += '<div class="xhead ok">✔ Лишних строк нет: все позиции есть в акте</div>';
      } else {
        h += `<div class="xhead warn">Нет в акте (${res.extras.length}). Отметьте и удалите:</div>` +
          res.extras.map(e => `<label class="xl" style="display:block" title="${mhEsc(e.reason)}"><input type="checkbox" data-i="${e.i}" ${e.sure ? "checked" : ""}>` +
            `${mhEsc(e.name)} — ${mhFmt(e.volume)} ${mhEsc(e.unit)}${e.sure ? "" : " <small>(?) " + mhEsc(e.reason) + "</small>"}</label>`).join("") +
          '<div><button id="xdel">Удалить отмеченные</button></div>';
      }
      h += (res.warnings || []).map(w => `<div class="xl warn">⚠ ${mhEsc(w)}</div>`).join("");
      if ((res.missing || []).length) h += `<div class="xl info">Есть в акте, нет в транзакции: ${mhEsc(res.missing.join("; "))}</div>`;
      box.innerHTML = h;
      show(true);
      const b = $("xdel");
      if (b) b.onclick = startRemoval;
    }
    async function find() {
      const lines = readLines();
      if (!lines.length) { say("⚠ Не нашёл строки вырабатываемой продукции", "warn"); return; }
      say("Ищу лишние строки…");
      const res = await ask("template_extras", {data: {enterprise: enterprise(), actId: MH.actId, actScope: MH.actScope, point: MH.point,
        lines: lines.map(l => ({name: l.name, volume: l.volume, unit: l.unit, pk: l.pk}))}});
      if (!res || res.error) { say(mhEsc(res ? res.error : "Нет ответа от сервиса (запущен ли он?)"), "error"); return; }
      last = {lines, res};
      render(lines, res);
    }
    function stepDelete() {
      const qd = mhLoad(MH_DEL_KEY);
      if (!qd) return;
      if (qd.tx !== txPk()) { mhClear(MH_DEL_KEY); return; }
      const lines = readLines();
      const find1 = pk => lines.find(l => l.pk === pk);
      if (qd.inflight) {
        if (find1(qd.inflight.pk)) {
          mhClear(MH_DEL_KEY);
          say(`✖ «${mhEsc(qd.inflight.name)}» не удалилась: Меркурий не принял запрос. Остановился. Удалено до этого: ${qd.done}.`, "error");
          return;
        }
        qd.done++;
        qd.inflight = null;
      }
      while (qd.items.length && !find1(qd.items[0].pk)) qd.items.shift();
      if (!qd.items.length) { mhClear(MH_DEL_KEY); say(`✔ Удалено строк: ${qd.done}`, "ok"); return; }
      const next = qd.items.shift();
      const ln = find1(next.pk);
      qd.inflight = next;
      mhSave(MH_DEL_KEY, qd);
      say(`Удаляю ${qd.done + 1} из ${qd.total}: ${mhEsc(next.name)}…`);
      const rel = ln.delUrl || `operatorui?_action=removeProducedProduction&traffic.pk=${ln.pk}&transactionPk=${txPk()}`;
      location.href = new URL(rel, location.href).href;
    }
    function startRemoval() {
      if (!last) return;
      const marked = [...box.querySelectorAll('input[type="checkbox"][data-i]')].filter(c => c.checked).map(c => last.lines[+c.dataset.i]);
      if (!marked.length) { box.insertAdjacentHTML("beforeend", '<div class="xl warn">Ничего не отмечено</div>'); return; }
      const noPk = marked.filter(l => !l.pk);
      if (noPk.length) { box.insertAdjacentHTML("beforeend", `<div class="xl error">Нет идентификатора строки: ${mhEsc(noPk.map(l => l.name).join(", "))}. Ничего не удалено.</div>`); return; }
      const list = marked.map(l => `• ${l.name} — ${mhFmt(l.volume)} ${l.unit}`).join("\n");
      if (!confirm(`Удалить из транзакции строк: ${marked.length}?\n\n${list}`)) return;
      if (marked.length > 8 && !confirm(`Удаляется больше 8 строк (${marked.length}). Точно продолжить?`)) return;
      mhSave(MH_DEL_KEY, {tx: txPk(), total: marked.length, done: 0, inflight: null, items: marked.map(l => ({pk: l.pk, name: l.name}))});
      stepDelete();
    }

    // ---------- «Заполнить карточки» ----------
    const prog = qd => (qd.done || 0) + (qd.okCount || 0) + (qd.removed || []).length + (qd.skipped || []).length;
    function showPlan() {
      if (!MH.actId) { say("⚠ Акт не выбран. Нажмите значок расширения вверху браузера, выберите убойник и акт.", "warn"); return; }
      const lines = readLines().filter(l => l.pk && l.editUrl);
      if (!lines.length) { say("⚠ Не нашёл строки с ссылкой «редактировать»", "warn"); return; }
      last = {lines, res: null};
      box.innerHTML = `<div class="xhead info">Карточек в транзакции: ${lines.length}. Акт: <b>${mhEsc(MH.actLabel)}</b></div>` +
        lines.map(l => `<div class="xl">• ${mhEsc(l.name)} — ${mhFmt(l.volume)} ${mhEsc(l.unit)}</div>`).join("") +
        '<div class="xl info">Каждую карточку сначала проверю по акту. Если всё верно, оставлю как есть. Если расходится: «Заполнить по акту», «Упаковка и маркировка», проверка, «Сохранить». ' +
        'Если такой позиции нет в акте, удалю строку из транзакции. При любой другой ошибке остановлюсь на этой карточке. Транзакцию не оформляю.</div>' +
        '<div><button id="xrun">Запустить</button></div>';
      show(true);
      $("xrun").onclick = () => {
        mhClear(MH_SAVED_KEY);
        mhSave(MH_FILL_KEY, {tx: txPk(), total: lines.length, done: 0, okCount: 0, removed: [], skipped: [], inflight: null,
          items: lines.map(l => ({pk: l.pk, name: l.name, editUrl: l.editUrl}))});
        stepFill();
      };
    }
    async function pause(html, cls) {       // обратный отсчёт с кнопкой «Стоп»; true, если не остановили
      let stopped = false;
      say(`${html} <button id="xstop">Стоп</button>`, cls);
      $("xstop").onclick = () => { stopped = true; mhClear(MH_FILL_KEY); say("Остановлено. Очередь сброшена.", "warn"); };
      await sleep(300);
      return !stopped;
    }
    async function stepFill() {
      const qd = mhLoad(MH_FILL_KEY);
      if (!qd) return;
      if (qd.tx !== txPk()) { mhClear(MH_FILL_KEY); return; }
      qd.okCount = qd.okCount || 0; qd.removed = qd.removed || []; qd.skipped = qd.skipped || [];
      const lines = readLines();
      const present = pk => lines.find(l => l.pk === pk);
      if (qd.inflight) {
        const it = qd.inflight;
        if (it.status === "ok") {                                   // карточка уже соответствовала акту
          qd.okCount++; qd.inflight = null;
        } else if (it.status === "deleting") {                       // вернулись после удаления лишней строки
          if (present(it.pk)) {
            mhClear(MH_FILL_KEY);
            say(`✖ Лишняя строка «${mhEsc(it.name)}» не удалилась: Меркурий не принял запрос. Остановился.`, "error");
            return;
          }
          qd.removed.push(it.name); qd.inflight = null;
        } else if (it.status === "extra") {                          // карточка сообщила, что позиции нет в акте
          const ln = present(it.pk);
          if (!ln) { qd.removed.push(it.name); qd.inflight = null; }
          else {
            mhSave(MH_FILL_KEY, Object.assign({}, qd, {inflight: null}));
            if (!(await pause(`Нет в акте, удаляю строку (${prog(qd) + 1} из ${qd.total}): ${mhEsc(it.name)}`, "warn"))) return;
            it.status = "deleting"; mhSave(MH_FILL_KEY, qd);
            const rel = ln.delUrl || `operatorui?_action=removeProducedProduction&traffic.pk=${ln.pk}&transactionPk=${txPk()}`;
            location.href = new URL(rel, location.href).href;
            return;
          }
        } else {
          const savedPk = sessionStorage.getItem(MH_SAVED_KEY);
          if (savedPk && savedPk === it.pk) { qd.done++; qd.inflight = null; mhClear(MH_SAVED_KEY); }
          else {
            say(`⏸ Карточка «${mhEsc(it.name)}» не сохранена (${prog(qd)} из ${qd.total} готово).` +
              (it.fail ? `<br>Причина: ${mhEsc(it.fail)}` : "") +
              '<br><button id="xretry">Повторить</button> <button id="xskip">Пропустить</button> <button id="xdrop">Стоп</button>', "warn");
            $("xretry").onclick = () => { it.tries = 0; it.status = null; it.fail = null; qd.inflight = it; mhSave(MH_FILL_KEY, qd); location.href = it.editUrl; };
            $("xskip").onclick = () => { qd.skipped.push(it.name); qd.inflight = null; mhSave(MH_FILL_KEY, qd); stepFill(); };
            $("xdrop").onclick = () => { mhClear(MH_FILL_KEY); say("Остановлено. Очередь сброшена.", "warn"); };
            return;
          }
        }
      }
      if (!qd.items.length) {
        mhClear(MH_FILL_KEY);
        say(`✔ Готово. Заполнено и сохранено: ${qd.done}, уже было верно: ${qd.okCount}` +
          (qd.removed.length ? `, удалено лишних: ${qd.removed.length} (${mhEsc(qd.removed.join("; "))})` : "") +
          (qd.skipped.length ? `, пропущено: ${qd.skipped.length} (${mhEsc(qd.skipped.join("; "))})` : "") +
          '. <button id="xchk">Проверить транзакцию</button>', "ok");
        $("xchk").onclick = () => checkBtn.click();
        return;
      }
      const next = qd.items.shift();
      mhSave(MH_FILL_KEY, qd);        // без inflight: если нажать «Стоп», очередь очистится
      if (!(await pause(`Следующая (${prog(qd) + 1} из ${qd.total}): ${mhEsc(next.name)}`))) return;
      next.tries = 0; next.status = null;
      qd.inflight = next;
      mhSave(MH_FILL_KEY, qd);
      location.href = next.editUrl;
    }

    // ---------- «Добавить сырьё» (живые животные) ----------
    const HEADS_RE = /(\d+)\s+голов[а-я]*\s*,\s*суммарный вес животных\s*-\s*(\d[\d\s\u00a0]*(?:[.,]\d+)?)\s*кг/gi;
    function rawHeads() {
      const tbl = hRaw.nextElementSibling;
      if (!tbl) return null;
      let n = null, w = null;
      for (const m of mhClean(tbl.innerText || tbl.textContent).matchAll(HEADS_RE)) {
        n = (n || 0) + parseInt(m[1], 10); w = (w || 0) + toNum(m[2]);
      }
      return n == null ? null : {heads: n, weight: w};
    }
    function rawLink() {
      for (const s of [hRaw, hRaw.nextElementSibling]) {
        const a = s && s.querySelector && s.querySelector('a[href*="addVetDocumentForm"]');
        if (a) return new URL(a.getAttribute("href"), location.href).href;
      }
      const a = document.querySelector('a[href*="addVetDocumentForm"]');
      return a ? new URL(a.getAttribute("href"), location.href).href : null;
    }
    async function showRawPlan() {
      if (!MH.actId) { say("⚠ Акт не выбран. Нажмите значок расширения вверху браузера, выберите убойник и акт.", "warn"); return; }
      say("Считываю данные акта…");
      const res = await ask("raw_plan", {data: {actId: MH.actId, actScope: MH.actScope}});
      if (!res || res.error) { say(mhEsc(res ? res.error : "Нет ответа от сервиса (запущен ли он?)"), "error"); return; }
      const link = rawLink(), have = rawHeads();
      let h = `<div class="xhead info">Сырьё: живые животные. Акт: <b>${mhEsc(res.label)}</b><br>` +
        `Владелец: <b>${mhEsc(res.owner || "не указан")}</b>, голов по акту: <b>${res.heads == null ? "нет в акте" : res.heads}</b>` +
        `, живой вес по плану: <b>${res.weight == null ? "не введён (вручную)" : mhFmt(res.weight) + " кг"}</b></div>`;
      if (have) h += `<div class="xl ${have.heads === res.heads ? "ok" : "warn"}">Уже в транзакции: ${have.heads} голов${have.weight ? ", " + mhFmt(have.weight) + " кг" : ""}</div>`;
      if (!link) h += '<div class="xl error">Не нашёл ссылку «Добавить» рядом с «Сырье»</div>';
      else if (res.heads == null) h += '<div class="xl warn">В акте нет числа голов: добавьте сырьё вручную</div>';
      else h += '<div class="xl info">Открою добавление сырья, найду записи живых животных этого владельца и выберу по числу голов. ' +
        'Суммарный вес животных и «Сохранить» остаются за вами.</div><div><button id="xrawgo">Открыть добавление сырья</button></div>';
      box.innerHTML = h; show(true);
      const go = $("xrawgo");
      if (go) go.onclick = () => {
        mhSave(MH_RAW_KEY, {tx: txPk(), heads: res.heads, weight: res.weight == null ? null : res.weight, owner: res.owner || "", label: res.label, stage: "search"});
        location.href = link;
      };
    }
    function checkRawReturn() {
      const r = mhLoad(MH_RAW_KEY);
      if (!r) return false;
      if (r.tx !== txPk() || r.stage !== "opened") { mhClear(MH_RAW_KEY); return false; }
      mhClear(MH_RAW_KEY);
      const have = rawHeads();
      if (have && have.heads === r.heads) say(`✔ Сырьё в транзакции: ${have.heads} голов${have.weight ? ", " + mhFmt(have.weight) + " кг" : ""}. Нажмите «Проверить шаблон».`, "ok");
      else if (have) say(`⚠ В транзакции сырья ${have.heads} голов, по акту ${r.heads}.`, "warn");
      else say("⚠ Сырьё в транзакции не найдено: запись не сохранена? Нажмите «Добавить сырьё» ещё раз.", "warn");
      return true;
    }

    // ---------- «Сырьё для заморозки» ----------
    function readRawLines() {
      const lines = [], tbl = hRaw.nextElementSibling;
      if (!tbl) return lines;
      for (const td of tbl.querySelectorAll("td")) {
        if (td.querySelector("table")) continue;
        const first = (td.innerText || "").split("\n").map(mhClean).find(x => x);
        const ln = first && lineFromCell(first, null, null);
        if (ln) lines.push({name: ln.name, volume: ln.volume, unit: ln.unit});
      }
      return lines;
    }
    async function showRawFreeze() {
      if (!MH.actId) { say("⚠ Акт не выбран. Нажмите значок расширения вверху браузера, выберите убойник и акт.", "warn"); return; }
      say("Считаю сырьё по акту…");
      const lines = readLines().map(l => ({name: l.name, volume: l.volume, unit: l.unit}));
      const res = await ask("raw_freeze_plan", {data: {actId: MH.actId, actScope: MH.actScope, lines, rawLines: readRawLines()}});
      if (!res || res.error) { say(mhEsc(res ? res.error : "Нет ответа от сервиса (запущен ли он?)"), "error"); return; }
      if (!res.frozen) { say("В шаблоне не заморозка: для свежей продукции сырьё — живые животные («Добавить сырьё»).", "warn"); return; }
      const todo = res.needs.filter(n => !n.have), link = rawLink();
      let h = `<div class="xhead info">Сырьё для заморозки. Акт: <b>${mhEsc(res.label)}</b>, дата записей ${mhEsc(res.date)}</div>`;
      h += res.needs.map(n => `<div class="xl ${n.have ? "ok" : "info"}">${n.have ? "✔" : "•"} ${mhEsc(n.title)}: ${mhFmt(n.volume)} ${n.unit === "шт" ? "шт" : "кг"}${n.have ? " — уже в сырье" : ""}</div>`).join("");
      if (!res.needs.length) h += '<div class="xl warn">В акте нет значений для сырья</div>';
      else if (!todo.length) h += '<div class="xl ok">Всё сырьё уже добавлено</div>';
      else if (!link) h += '<div class="xl error">Не нашёл ссылку «Добавить» рядом с «Сырье»</div>';
      else h += `<div class="xl info">Скрипт по очереди найдёт записи журнала за ${mhEsc(res.date)} с нужным весом, впишет объём и сохранит (перед каждым сохранением пауза и кнопка «Стоп»).</div><div><button id="xrfgo">Добавить недостающее (${todo.length})</button></div>`;
      box.innerHTML = h; show(true);
      const go = $("xrfgo");
      if (go) go.onclick = () => {
        mhSave(MH_RAWF_KEY, {tx: txPk(), actId: MH.actId, actScope: MH.actScope, date: res.date, label: res.label,
          items: todo.map(n => ({...n, status: "todo"})), idx: 0, stage: "search"});
        location.href = link;
      };
    }
    function checkRawFreezeReturn() {
      const r = mhLoad(MH_RAWF_KEY);
      if (!r) return false;
      if (r.tx !== txPk()) { mhClear(MH_RAWF_KEY); return false; }
      if (r.stage === "search") { mhClear(MH_RAWF_KEY); return false; }
      if (r.stage === "saving" && r.items[r.idx]) r.items[r.idx].status = "done";
      if ((r.stage === "saving" || r.stage === "savingPart") && r.lastPick) mhMarkUsed(r.lastPick);
      mhClear(MH_RAWF_KEY);
      const done = r.items.filter(i => i.status === "done").length, left = r.items.filter(i => i.status === "todo").length;
      say(left ? `⚠ Сырьё добавлено: ${done} из ${r.items.length}. Остановилось на «${mhEsc((r.items.find(i => i.status !== "done") || {}).title || "")}». Нажмите «Сырьё для заморозки» ещё раз.`
        : `✔ Сырьё добавлено (${done}). Нажмите «Проверить шаблон».`, left ? "warn" : "ok");
      return true;
    }

    $("xraw").onclick = showRawPlan;
    $("xrawf").onclick = showRawFreeze;
    $("xfind").onclick = find;
    $("xfillall").onclick = showPlan;
    checkRawReturn();
    checkRawFreezeReturn();
    stepDelete();
    stepFill();
  }
  loadMhState(() => { init(); });
})();

// ================= Страница КАРТОЧКИ продукции в транзакции (пакетная проверка и заполнение) =================
(function () {
  const form = document.querySelector('form[name="contractAddForm"]');
  if (!form || !form.querySelector('[name="inputWeight"]') || !document.querySelector("#productNameList")) return;
  const tplFlag = q('input[name="template"]');
  if (tplFlag && tplFlag.value === "true") return;
  const pkEl = q('input[name="pk"]');
  const pk = pkEl ? pkEl.value : "";
  const qd = mhLoad(MH_FILL_KEY);
  if (!qd || !qd.inflight || qd.inflight.pk !== pk) return;          // карточку открыли не из очереди

  const saveBtn = q("#saveBtn");
  if (saveBtn) saveBtn.addEventListener("click", () => sessionStorage.setItem(MH_SAVED_KEY, pk), true);

  qd.inflight.tries = (qd.inflight.tries || 0) + 1;                   // защита от зацикливания
  mhSave(MH_FILL_KEY, qd);

  (async () => {
    let root = mhFindPanel("fill", /Меркурий-помощник/);
    for (let i = 0; !root && i < 30; i++) { await sleep(250); root = mhFindPanel("fill", /Меркурий-помощник/); }
    if (!root) return;
    const $ = id => root.getElementById(id);
    const info = $("info"), body = $("body");
    info.insertAdjacentHTML("beforebegin", '<div class="row" id="xbatch"></div>');
    const bx = $("xbatch");
    const n = (qd.done || 0) + (qd.okCount || 0) + (qd.removed || []).length + (qd.skipped || []).length + 1;
    const tag = `Пакетно ${n} из ${qd.total}: ${mhEsc(qd.inflight.name)}`;
    let aborted = false;
    const guard = () => { if (aborted) throw new Error("stop"); };
    const msg = h => { bx.innerHTML = `<div class="line info">${tag}<br>${h} <button id="xbstop">Стоп</button></div>`; $("xbstop").onclick = () => { aborted = true; mhClear(MH_FILL_KEY); bx.innerHTML = '<div class="line warn">Остановлено. Очередь сброшена.</div>'; }; };
    const fail = raw => {                                              // raw — обычный текст, экранируется здесь
      aborted = true;
      qd.inflight.fail = String(raw).slice(0, 600); mhSave(MH_FILL_KEY, qd);
      bx.innerHTML = `<div class="line error">${tag}<br>✖ ${mhEsc(raw)}<br>Исправьте карточку вручную и нажмите «Сохранить»: очередь продолжится. ` +
        'Чтобы прервать, нажмите «Отмена» и в транзакции «Стоп» или «Пропустить».</div>';
    };
    const txId = () => { const e = q('input[name="transactionPk"]'); return (e && e.value) || qd.tx; };
    const backToTransaction = async status => {
      qd.inflight.status = status; mhSave(MH_FILL_KEY, qd);
      await sleep(800);
      guard();
      location.href = new URL(`operatorui?_action=showTransactionForm&transactionPk=${txId()}`, location.href).href;
      await sleep(10000);
    };
    const errorsOf = () => [...body.querySelectorAll(".line.error")].map(e => mhClean(e.textContent));
    const runCheck = async () => {
      body.innerHTML = '<div class="line info" id="stale">проверка…</div>';
      $("check").click();
      const fresh = await waitFor(() => !body.querySelector("#stale") && mhClean(body.textContent), 15000);
      guard();
      return !!fresh;
    };
    if (qd.inflight.tries > 1) { fail("карточка загрузилась повторно (Меркурий вернул её после сохранения). Автоматика остановлена."); return; }

    try {
      await new Promise(r => loadMhState(r));
      if (!MH.actId) { fail("не выбран акт (значок расширения)"); return; }
      await sleep(1800);                                              // дать странице закончить инициализацию
      guard();

      // 1) Сначала сверка с актом: если карточка уже верна, ничего не трогаем
      msg("сверяю с актом…");
      if (!(await runCheck())) { fail("проверка не ответила"); return; }
      if ([...body.querySelectorAll(".line")].some(e => /В акте нет значения/.test(e.textContent))) {
        msg("в акте нет значения для этой позиции, возвращаюсь для удаления строки"); await backToTransaction("extra"); return;
      }
      if (!errorsOf().length) { msg("уже соответствует акту, возвращаюсь"); await backToTransaction("ok"); return; }

      // 2) Расхождение: заполняем по акту
      msg("заполняю по акту…");
      $("fill").click();
      const f = await waitFor(() => /Заполнено \(/.test(info.textContent) || info.querySelector(".error"), 25000);
      guard();
      if (!f) { fail("«Заполнить по акту» не ответило"); return; }
      const fe = info.querySelector(".error");
      if (fe) {
        const t = mhClean(fe.textContent);
        if (/нет соответствия строке акта/.test(t)) { msg("такой позиции нет в акте, возвращаюсь для удаления строки"); await backToTransaction("extra"); return; }
        fail(t); return;
      }
      const noVal = [...info.querySelectorAll(".warn")].map(e => mhClean(e.textContent)).find(t => /В акте нет значения/.test(t));
      // В акте нет значения для этой позиции (финноз, проварка, утиль, язык и т.д.) — строку удаляем, упаковку не трогаем
      if (noVal) { msg("в акте нет значения для этой позиции, возвращаюсь для удаления строки"); await backToTransaction("extra"); return; }
      await sleep(1500);                                              // предназначение подставляется после заполнения
      guard();
      msg("упаковка и маркировка…");
      $("fillpack").click();
      await sleep(300);
      const p = await waitFor(() => { const t = mhClean(info.textContent); return t && t !== "Выполняю…" ? t : null; }, 40000);
      guard();
      if (!p) { fail("«Упаковка и маркировка» не ответило"); return; }
      const bad = info.querySelector(".error") || info.querySelector(".warn");
      if (bad) { fail(mhClean(info.textContent)); return; }
      await sleep(1200);
      guard();

      // 3) Повторная сверка и сохранение
      msg("проверяю результат…");
      if (!(await runCheck())) { fail("проверка не ответила"); return; }
      const errs = errorsOf();
      if (errs.length) { fail(`после заполнения остались ошибки (${errs.length}): ${errs.slice(0, 6).join("; ")}`); return; }
      msg("сохраняю…");
      await sleep(500);
      guard();
      const sb = q("#saveBtn");
      if (!sb) { fail("не нашёл кнопку «Сохранить»"); return; }
      sb.click();
      await sleep(10000);                                             // при успехе страница сменится раньше
      if (!aborted) fail("карточка не сохранилась (на странице могли появиться сообщения об ошибках)");
    } catch (e) {
      if (!aborted) fail("сбой: " + (e && e.message || e));
    }
  })();
})();


// ================= Страница ДОБАВЛЕНИЯ СЫРЬЯ (живые животные) =================
(function () {
  if (!document.querySelector("#realTrafficFindForm")) return;
  const txEl = q('form[name="contractAddForm"] input[name="transactionPk"]');
  const qd = mhLoad(MH_RAW_KEY);
  if (!qd || !txEl || qd.tx !== txEl.value || (qd.stage !== "search" && qd.stage !== "opened")) return;
  qd.stage = "opened"; mhSave(MH_RAW_KEY, qd);

  (async () => {
    await new Promise(r => loadMhState(r));
    const root = mhPanel("Меркурий-помощник: сырьё", 400, '<div class="row" id="rinfo"></div><div class="row" id="rbody"></div>');
    const $ = id => root.getElementById(id);
    const info = $("rinfo"), list = $("rbody");
    const say = (h, c) => { info.innerHTML = `<div class="line ${c || "info"}">${h}</div>`; };
    const stopBtn = ' <button id="rstop">Стоп</button>';
    let stopped = false;
    const guard = () => { if (stopped) throw new Error("stop"); };
    const arm = () => { const b = $("rstop"); if (b) b.onclick = () => { stopped = true; mhClear(MH_RAW_KEY); say("Остановлено.", "warn"); }; };
    const fail = t => { say("✖ " + mhEsc(t) + "<br>Добавьте сырьё вручную.", "error"); };
    const rowOf = tr => {
      const m = (tr.getAttribute("onclick") || "").match(/chooseTraffic\((\d+)\)/);
      const tds = tr.querySelectorAll("td");
      const cell = i => mhClean(tds[i] ? tds[i].textContent : "");
      const left = cell(1).match(/^(\d+(?:[.,]\d+)?)\s*голов/i);
      return {id: m && m[1], name: cell(0), left: left ? parseFloat(left[1].replace(",", ".")) : null, leftText: cell(1),
        born: cell(2), owner: cell(4).replace(/\s*\([^)]*\)\s*$/, ""), tr};
    };
    const choose = async (row, heads) => {
      say(`Открываю запись ${mhEsc(row.owner)} (${mhEsc(row.leftText)})…`);
      const w = await mhRawOpenRow(row.id, {findRow: id => mhRawFindRow(id, document, MH_LIST), runInPage, waitFor,
        formReady: () => (q("#input-weight") && q("#animal-total-weight") ? q("#input-weight") : null)});
      if (!w) {
        if (mhRawHeal(qd, 0)) {
          mhSave(MH_RAW_KEY, qd);
          say(`⟳ Форма записи не открылась. Обновляю страницу и повторяю (${qd.heal.n} из ${MH_RAW_HEAL_MAX})…`, "warn");
          setTimeout(() => location.reload(), 700);
          return;
        }
        fail("форма записи не открылась (три попытки)"); return;
      }
      const listed = document.querySelectorAll("#tbodyAnimalList tr").length;
      let msg = "";
      if (listed) {
        msg = `В описи ${listed} животн. — число голов отметьте в описи вручную.`;
      } else if (heads <= row.left) {
        setVal(w, String(heads)); msg = `Число голов: <b>${heads}</b>. `;
      } else { msg = `⚠ В записи только ${row.left} голов, нужно ${heads}. Число голов проверьте вручную. `; }
      const wt = q("#animal-total-weight");
      wt.style.outline = "3px solid #c62828"; wt.scrollIntoView({block: "center"}); wt.focus();
      say(`✔ Выбрано: ${mhEsc(row.owner)}, ${mhEsc(row.leftText)}. ${msg}<br><b>Укажите «Суммарный вес животных (кг)»</b> (поле выделено) и нажмите «Сохранить» сами.`, "ok");
      list.innerHTML = "";
    };
    try {
      const owner = qd.owner, heads = qd.heads;
      say(`Ищу живых животных. Владелец: <b>${mhEsc(owner || "любой")}</b>, голов: <b>${heads}</b>…${stopBtn}`); arm();
      await sleep(800); guard();
      let tbl = await mhRunSearch({perishable: "animal", keyword: ""});
      guard();
      let rows = [], pick = null;
      for (let pg = 0; pg < 30; pg++) {
        rows = [...tbl.querySelectorAll("tr.active")].map(rowOf).filter(r => r.id);
        pick = mhPickRaw(rows, heads, owner);
        if (pick.auto) break;
        const nxt = await mhNextPage(tbl);
        guard();
        if (!nxt) break;
        tbl = nxt;
      }
      if (!rows.length) { fail("записей живых животных нет"); return; }
      if (pick.auto) { say(`Нашёл запись: ${mhEsc(pick.why)}.`); await choose(pick.auto, heads); return; }
      say(`⚠ ${mhEsc(pick.why)}.`, "warn");
      const show = pick.pool.length ? pick.pool : rows;
      list.innerHTML = show.map((r, i) => `<div class="line"><button data-i="${i}">Выбрать</button> <b>№ ${mhEsc(r.id)}</b> · ${mhEsc(r.owner)} · ${mhEsc(r.leftText)} · ${mhEsc(r.born)}</div>`).join("");
      list.querySelectorAll("button[data-i]").forEach(b => { b.onclick = () => choose(show[+b.dataset.i], heads); });
    } catch (e) { if (!stopped) fail("сбой: " + (e && e.message || e)); }
  })();
})();


// ================= Страница ДОБАВЛЕНИЯ СЫРЬЯ для заморозки =================
(function () {
  if (!document.querySelector("#realTrafficFindForm")) return;
  const txEl = q('form[name="contractAddForm"] input[name="transactionPk"]');
  const qd = mhLoad(MH_RAWF_KEY);
  if (!qd || !txEl || qd.tx !== txEl.value) return;

  (async () => {
    await new Promise(r => loadMhState(r));
    const root = mhPanel("Меркурий-помощник: сырьё для заморозки", 420, '<div class="row" id="rinfo"></div><div class="row" id="rbody"></div>');
    const $ = id => root.getElementById(id);
    const info = $("rinfo"), list = $("rbody");
    let stopped = false;
    const say = (h, c) => { info.innerHTML = `<div class="line ${c || "info"}">${h}</div>`; };
    const stopBtn = ' <button id="rstop">Стоп</button>';
    const arm = () => { const b = $("rstop"); if (b) b.onclick = () => { stopped = true; say("Остановлено. Состояние сохранено: вернитесь в транзакцию.", "warn"); }; };
    const guard = () => { if (stopped) throw new Error("stop"); };
    const save = () => mhSave(MH_RAWF_KEY, qd);
    const fail = t => { say("✖ " + mhEsc(t) + "<br>Остальное добавьте вручную или нажмите «Сырьё для заморозки» в транзакции.", "error"); };
    const rowOf = tr => {
      const m = (tr.getAttribute("onclick") || "").match(/chooseTraffic\((\d+)\)/);
      const tds = tr.querySelectorAll("td");
      const cell = i => mhClean(tds[i] ? tds[i].textContent : "");
      const left = cell(1).match(/^(\d+(?:[.,]\d+)?)\s*(кг|шт|тонн)/i);
      const date = (cell(2).match(/\d{2}\.\d{2}\.\d{4}/) || [""])[0];
      return {id: m && m[1], name: cell(0), left: left ? parseFloat(left[1].replace(",", ".")) * (/тонн/i.test(left[2]) ? 1000 : 1) : null,
        leftText: cell(1), date, stamp: cell(5), tr};
    };
    const step = () => qd.items[qd.idx];
    const heal = why => {          // то, что раньше делали вручную: обновить страницу и повторить позицию (не больше MH_RAW_HEAL_MAX раз)
      if (!mhRawHeal(qd, qd.idx)) return false;
      save();
      say(`⟳ ${mhEsc(why)}. Обновляю страницу и повторяю (${qd.heal.n} из ${MH_RAW_HEAL_MAX})…`, "warn");
      setTimeout(() => location.reload(), 700);
      return true;
    };

    // страница открыта после «Сохранить и добавить еще» — предыдущая позиция добавлена
    if ((qd.stage === "saving" || qd.stage === "savingPart") && qd.lastPick) { mhMarkUsed(qd.lastPick); qd.lastPick = null; }
    if (qd.stage === "saving") { const prev = step(); if (prev) prev.status = "done"; qd.idx++; delete qd.picks; qd.pi = 0; }
    qd.stage = "search"; save();

    try {
      while (qd.idx < qd.items.length) {
        const it = step();
        say(`(${qd.idx + 1}/${qd.items.length}) ${mhEsc(it.title)}: ${mhFmt(it.volume)} ${it.unit}…${stopBtn}`); arm();
        await sleep(600); guard();
        const parseRows = t => [...t.querySelectorAll("tr.active")].map(rowOf).filter(r => r.id);
        const kw = MH_KEYWORD[it.kind] || "";
        let tbl = await mhRunSearch({perishable: it.perishable, keyword: kw, date: qd.date});
        guard();
        let rows = parseRows(tbl);
        if (!rows.length && kw) {
          say(`По слову «${mhEsc(kw)}» записей нет, ищу без него…${stopBtn}`); arm();
          tbl = await mhRunSearch({perishable: it.perishable, keyword: "", date: qd.date});
          guard();
          rows = parseRows(tbl);
        }
        const resumed = qd.picks && qd.pi > 0;
        let res = null;
        const usedMap = mhUsed(), hidden = [];
        const toData = rs => rs.map(r => ({id: r.id, name: r.name, left: r.left, date: r.date, stamp: r.stamp}));
        for (let pg = 0; pg < 30; pg++) {
          rows = parseRows(tbl);
          const vis = resumed ? rows : rows.filter(r => !usedMap[String(r.id)]);
          rows.filter(r => usedMap[String(r.id)] && !hidden.some(h => h.id === r.id)).forEach(r => { if (!resumed) hidden.push(r); });
          res = resumed ? {picks: qd.picks} : await ask("raw_freeze_match", {data: {actId: qd.actId, actScope: qd.actScope, need: it, rows: toData(vis)}});
          guard();
          if (!res || res.error) { fail(res ? res.error : "нет ответа сервиса"); return; }
          const found = res.picks.length && (!resumed || rows.some(r => r.id === res.picks[0].id));
          if (found || (res.candidates || []).length > 1) break;
          const nxt = await mhNextPage(tbl);
          guard();
          if (!nxt) break;
          tbl = nxt;
          say(`(${qd.idx + 1}/${qd.items.length}) ${mhEsc(it.title)}: ищу на следующей странице списка…${stopBtn}`); arm();
        }
        let usedNote = "";
        const hiddenHere = hidden.filter(r => r.tr && r.tr.isConnected);     // кликать можно только по строкам текущей страницы
        if (!resumed && !res.picks.length && !/несколько/.test(res.why || "") && hiddenHere.length) {
          const again = await ask("raw_freeze_match", {data: {actId: qd.actId, actScope: qd.actScope, need: it, rows: toData(hiddenHere)}});
          guard();
          if (again && !again.error && (again.picks.length || /несколько/.test(again.why || ""))) {
            res = again; rows = hiddenHere.slice(); usedNote = " (запись уже использовалась ранее — проверьте, что она свободна)";
          }
        } else if (hidden.length && !resumed) usedNote = ` (исключено ранее использованных записей: ${hidden.length})`;
        if (!res.picks.length) {
          if (!/несколько/.test(res.why || "") && heal(res.why || "нет записи с нужным весом")) return;
          say(`⚠ ${mhEsc(it.title)}: ${mhEsc(res.why)}.${mhEsc(usedNote)}<br><small>${mhEsc(mhRawDiag(rows.map(r => ({left: r.left, date: r.date})), mhFmt(it.volume), qd.date))}</small>`, "warn");
          const cands = (res.candidates || []).map(c => rows.find(r => r.id === c.id)).filter(Boolean);
          list.innerHTML = cands.length ? cands.map((r, i) => `<div class="line"><button data-i="${i}">Выбрать</button> <b>№ ${mhEsc(r.id)}</b> · ${mhEsc(r.name)} · ${mhEsc(r.leftText)} · ${mhEsc(r.date)} · ${mhEsc(r.stamp)}</div>`).join("")
            : '<div class="line muted">Подходящих записей нет. Пропустите позицию или добавьте вручную.</div>';
          list.innerHTML += '<div class="line"><button id="rskip">Пропустить позицию</button> <button id="rforget" title="Стереть память о ранее использованных записях">Забыть использованные записи</button></div>';
          $("rforget").onclick = () => { mhForgetUsed(); $("rforget").textContent = "Забыто ✔"; };
          const choice = await new Promise(resolve => {
            list.querySelectorAll("button[data-i]").forEach(b => { b.onclick = () => resolve({pick: cands[+b.dataset.i]}); });
            $("rskip").onclick = () => resolve({skip: true});
          });
          list.innerHTML = "";
          if (choice.skip) { it.status = "skip"; qd.idx++; save(); continue; }
          res.picks = [{id: choice.pick.id, left: choice.pick.left, take: Math.min(choice.pick.left, it.volume)}];
        }
        qd.picks = res.picks; qd.pi = resumed ? qd.pi : 0;
        const pick = qd.picks[qd.pi], row = rows.find(r => r.id === pick.id);
        if (!row) { if (heal("запись исчезла из списка")) return; fail("запись исчезла из списка"); return; }
        say(`Выбрана запись <b>№ ${mhEsc(row.id)}</b>: ${mhEsc(row.name)}, ${mhEsc(row.leftText)}.${mhEsc(usedNote)} Заполняю…${stopBtn}`); arm();
        const w = await mhRawOpenRow(row.id, {findRow: id => mhRawFindRow(id, document, MH_LIST), formReady: () => q("#input-weight"), runInPage, waitFor});
        guard();
        if (!w) { if (heal("форма записи не открылась")) return; fail("форма записи не открылась (три попытки)"); return; }
        setVal(w, String(pick.take));
        const last = qd.idx === qd.items.length - 1 && qd.pi === qd.picks.length - 1;
        say(`✔ ${mhEsc(it.title)}: объём ${mhFmt(pick.take)}. Сохраняю через 2 сек…${stopBtn}`, "ok"); arm();
        await sleep(2000); guard();
        qd.lastPick = {id: pick.id, left: pick.left, take: pick.take};
        qd.stage = "saving"; if (qd.pi < qd.picks.length - 1) { qd.pi++; qd.stage = "savingPart"; } save();
        const action = last ? "addVetDocument" : "addNextVetDocument";
        const btn = [...document.querySelectorAll("button.positive")].find(b => (b.getAttribute("onclick") || "").includes(`"${action}"`) || (b.getAttribute("onclick") || "").includes(`&quot;${action}&quot;`));
        if (!btn) { fail("не нашёл кнопку «Сохранить»"); return; }
        btn.click();
        await sleep(15000);
        if (!stopped) fail("после «Сохранить» страница не перешла дальше — проверьте сообщения Меркурия");
        return;
      }
      qd.stage = "done"; save();
      say("✔ Все позиции обработаны. Возвращаюсь в транзакцию…", "ok");
      await sleep(800);
      location.href = `operatorui?_action=showTransactionForm&transactionPk=${qd.tx}&pageList=&all=true`;
    } catch (e) {
      if (!stopped) {
        if (/не обновился|не нашёл переключатель/.test(String(e && e.message)) && heal("сбой поиска: " + e.message)) return;
        fail("сбой: " + (e && e.message || e));
      }
    }
  })();
})();

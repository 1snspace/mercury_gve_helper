"""Страница «Настройки → Правила»: разделы открываются кнопками, поиск по правилам, отметки несохранённого, проверка правил и общее сохранение.

Подключается в chrome.py к странице /admin. Не меняет сами формы правил: после того как страница нарисовала разделы (renderForm), этот код
группирует их в «кнопки-разделы», добавляет поле «Допуск выморозки» (freeze_tolerance) и полосу «Сохранить всё».
Проверка значений - в rules_check.py (/admin/api/rules/check).
"""

RULES_SCRIPT = r"""<style>
 #rlBar{position:sticky;top:var(--hdr,56px);z-index:60;background:#f6f7f9;padding:6px 0 8px;margin-bottom:8px}
 .rl-pills{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:8px}
 .rl-pills button{border:1px solid #d4d4d8;background:#fff;border-radius:999px;padding:7px 14px;cursor:pointer;font-size:14px;color:#3f3f46}
 .rl-pills button.on{background:#4338ca;color:#fff;border-color:#4338ca}
 .rl-pills button.dim{opacity:.4}
 .rl-pills .rl-n{display:inline-block;min-width:18px;margin-left:6px;padding:0 6px;border-radius:999px;background:#f59e0b;color:#fff;font-size:12px;line-height:18px}
 .rl-pills .rl-n:empty{display:none}.rl-pills .rl-h{background:#e4e4e7;color:#52525b}
 .rl-tools{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
 #rlQ{min-width:260px;padding:7px 10px;border:1px solid #d4d4d8;border-radius:8px;font-size:14px}
 #rlChkOut{margin-top:8px}
 .rl-sum{padding:8px 12px;border-radius:8px;background:#fff;border:1px solid #e4e4e7;margin-bottom:6px}
 .rl-p{display:block;width:100%;text-align:left;border:none;background:#fff;border-left:4px solid #d4d4d8;padding:6px 10px;margin:3px 0;cursor:pointer;font-size:13px}
 .rl-p.error{border-left-color:#dc2626;background:#fef2f2}.rl-p.warn{border-left-color:#f59e0b;background:#fffbeb}.rl-p.info{border-left-color:#a1a1aa}
 .rl-p code{color:#71717a;font-size:12px;margin-left:6px}
 .rl-flash{outline:3px solid #f59e0b;outline-offset:2px;transition:outline-color 1s}
 .rl-dirty{background:#fffbeb!important;box-shadow:inset 0 0 0 1px #f59e0b}
 #rlSave{position:sticky;bottom:0;z-index:60;display:none;gap:12px;align-items:center;flex-wrap:wrap;background:#fff;border:1px solid #f59e0b;border-radius:12px;padding:10px 14px;box-shadow:0 -2px 10px #0002;margin-top:10px}
 #rlSave.show{display:flex}
</style><script>
(function(){
 if(typeof renderForm!=='function'||window.__rlInit)return;window.__rlInit=true;
 const RL={active:localStorage.getItem('rlActive')||'',q:'',base:new Set(),hits:{}};
 const $=id=>document.getElementById(id);
 const norm=s=>String(s||'').toLowerCase().replace(/ё/g,'е');
 const secTitle=s=>{const h=s.querySelector('h3');return h?[...h.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent).join('').trim():s.id};
 const fields=()=>[...document.querySelectorAll('#rulesForm [data-path]')];
 const dirty=()=>fields().filter(el=>el.dataset.init!==undefined&&el.value!==el.dataset.init);
 const secs=()=>[...document.querySelectorAll('#rulesForm > .card[id^="sec-"]')];
 const jsonPane=()=>{const b=$('rulesBox');return b?b.closest('details'):null};
 const panels=()=>{const o=secs().map(s=>({id:s.id,title:secTitle(s),el:s}));
  const j=jsonPane();if(j)o.push({id:'rl-json',title:'JSON (для опытных)',el:j});
  const d=$('dataCard');if(d)o.push({id:'rl-data',title:'База актов',el:d});return o};
 function itemText(el){const c=el.cloneNode(true);c.querySelectorAll('select,textarea').forEach(x=>x.remove());   // варианты списка не ищем: только выбранное значение
  return norm(c.textContent+' '+[...el.querySelectorAll('input,select,textarea')].map(i=>i.tagName==='SELECT'?(i.selectedOptions[0]||{}).text:i.value).join(' '))}
 function applyFilter(){
  const q=norm(RL.q.trim());RL.hits={};
  secs().forEach(sec=>{
   const items=[...sec.querySelectorAll('label, table.dt tr')];
   const titleHit=q&&norm(secTitle(sec)).includes(q);let n=0;
   items.forEach(it=>{const m=!q||titleHit||itemText(it).includes(q);it.style.display=m?'':'none';if(q&&m&&!titleHit)n++});
   RL.hits[sec.id]=q?(titleHit?items.length:n):0;
  });
 }
 function view(){
  const q=RL.q.trim(),ps=panels();
  if(!ps.some(p=>p.id===RL.active))RL.active=ps.length?ps[0].id:'';
  ps.forEach(p=>{
   const isSec=p.id.startsWith('sec-');
   const show=q?(isSec&&RL.hits[p.id]>0):p.id===RL.active;
   p.el.style.display=show?'':'none';
   if(p.id==='rl-json'&&show)p.el.open=true;
  });
  const bar=$('rlPills');
  if(bar)bar.innerHTML=ps.map(p=>{
   const cnt=dirtyIn(p),h=q&&p.id.startsWith('sec-')?RL.hits[p.id]:0;
   const cls=(q?(p.id.startsWith('sec-')&&RL.hits[p.id]>0?'on':'dim'):(p.id===RL.active?'on':''));
   return `<button data-sec="${p.id}" class="${cls}">${p.title}<span class="rl-n ${h&&!cnt?'rl-h':''}">${cnt||h||''}</span></button>`}).join('');
  bar&&bar.querySelectorAll('button').forEach(b=>b.onclick=()=>{RL.q='';const qi=$('rlQ');if(qi)qi.value='';applyFilter();RL.active=b.dataset.sec;localStorage.setItem('rlActive',RL.active);view()});
  paintDirty();
 }
 function dirtyIn(p){return p.el.querySelectorAll?dirty().filter(el=>p.el.contains(el)).length:0}
 function paintDirty(){
  const d=dirty();fields().forEach(el=>el.classList.toggle('rl-dirty',el.dataset.init!==undefined&&el.value!==el.dataset.init));
  const s=$('rlSave');if(!s)return;
  s.classList.toggle('show',d.length>0);
  const names=panels().filter(p=>p.id.startsWith('sec-')&&dirtyIn(p)).map(p=>p.title);
  $('rlSaveInfo').textContent=d.length?`Изменено полей: ${d.length}${names.length?' (разделы: '+names.join(', ')+')':''}`:'';
 }
 function msg(t,ok){const m=$('rlMsg');if(m){m.textContent=t;m.className=ok?'ok':'err'}}
 async function problems(out){
  const r=await fetch('/admin/api/rules/check',{method:'POST',headers:J,body:JSON.stringify(out)});return (await r.json()).problems||[];
 }
 const key=p=>p.level+'|'+p.path+'|'+p.message;
 function goto(path){
  const el=document.querySelector('#rulesForm [data-path="'+path+'"]');
  if(!el){RL.q='';RL.active='rl-json';applyFilter();view();msg('Этого значения нет в форме: его можно поправить в режиме JSON',false);return}
  RL.q='';const qi=$('rlQ');if(qi)qi.value='';applyFilter();
  RL.active=el.closest('.card[id^="sec-"]').id;localStorage.setItem('rlActive',RL.active);view();
  el.scrollIntoView({block:'center',behavior:'smooth'});el.focus();el.classList.add('rl-flash');setTimeout(()=>el.classList.remove('rl-flash'),1800);
 }
 function showProblems(list,box){
  const e=list.filter(p=>p.level==='error').length,w=list.filter(p=>p.level==='warn').length,i=list.filter(p=>p.level==='info').length;
  box.innerHTML=`<div class="rl-sum">${e||w?`<b>Ошибок: ${e} · предупреждений: ${w}</b>`:'<b class="ok">✔ Ошибок и предупреждений нет</b>'}${i?` · заметок: ${i}`:''}</div>`+
   list.map(p=>`<button class="rl-p ${p.level}" data-pp="${p.path}">${p.level==='error'?'✖':p.level==='warn'?'⚠':'ℹ'} ${String(p.message).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]))}<code>${p.path}</code></button>`).join('');
  box.querySelectorAll('.rl-p').forEach(b=>b.onclick=()=>goto(b.dataset.pp));
 }
 async function check(){
  const {out,errs}=collect($('rulesForm'));const box=$('rlChkOut');
  if(errs.length){box.innerHTML='<div class="rl-sum err">'+errs[0]+'</div>';return}
  try{showProblems(await problems(out),box)}catch(e){box.innerHTML='<div class="rl-sum err">Сервис недоступен</div>'}
 }
 async function saveAll(){
  const {out,errs}=collect($('rulesForm'));
  if(errs.length){msg(errs[0],false);return}
  let list=[];try{list=await problems(out)}catch(e){}
  const fresh=list.filter(p=>!RL.base.has(key(p)));
  const bad=fresh.filter(p=>p.level==='error');
  if(bad.length){showProblems(list,$('rlChkOut'));msg('Не сохранено: '+bad[0].message,false);goto(bad[0].path);return}
  const warn=fresh.filter(p=>p.level==='warn');
  if(warn.length&&!confirm('Есть предупреждения:\n• '+warn.map(p=>p.message).join('\n• ')+'\n\nСохранить всё равно?'))return;
  if(await post(out)){msg('Сохранено. Перезапускаю сервис…',true);window.__rlSaved=true;svc('restart')}else msg('Ошибка сохранения',false);
 }
 function enhance(){
  const form=$('rulesForm');if(!form)return;
  // Допуск выморозки (freeze_tolerance) был только в JSON
  const tol=$('sec-tol');
  if(tol&&!tol.querySelector('[data-path="freeze_tolerance"]')&&typeof num==='function'){
   const row=tol.querySelector('.row');
   if(row)row.insertAdjacentHTML('beforeend',num('Допуск выморозки, ± п.п. (редактор актов и итоги за день)','freeze_tolerance'));
  }
  // общее сохранение вместо кнопок в каждом разделе
  form.querySelectorAll('button[onclick^="saveSection"]').forEach(b=>{const p=b.parentElement;if(p)p.remove()});
  const intro=[...document.querySelectorAll('#rulesPane > .card small')].find(s=>/Каждый раздел сохраняется/.test(s.textContent));
  if(intro)intro.textContent='Правила хранятся в rules.json. Меняйте значения в любых разделах: изменённые поля подсвечены, а у кнопки раздела видно число правок. Затем нажмите «Сохранить всё и применить»: сервис проверит значения, перезапустится сам, и новые значения начнут действовать. Перед сохранением предыдущая версия копируется в rules.json.bak.';
  fields().forEach(el=>{el.dataset.init=el.value});
  const pane=$('rulesPane');
  if(!$('rlBar')){
   const bar=document.createElement('div');bar.id='rlBar';
   bar.innerHTML='<div class="rl-pills" id="rlPills"></div><div class="rl-tools"><input id="rlQ" type="search" placeholder="Поиск по правилам: например, «упаковка» или «срок»"><button class="sec" id="rlChk">✔ Проверить правила</button></div><div id="rlChkOut"></div>';
   pane.insertBefore(bar,form);
   $('rlQ').oninput=ev=>{RL.q=ev.target.value;applyFilter();view()};
   $('rlChk').onclick=check;
   const s=document.createElement('div');s.id='rlSave';
   s.innerHTML='<span id="rlSaveInfo"></span><button class="primary" id="rlSaveBtn">Сохранить всё и применить</button><button class="sec" id="rlReset">Отменить изменения</button><span id="rlMsg" class="msg"></span>';
   pane.appendChild(s);
   $('rlSaveBtn').onclick=saveAll;
   $('rlReset').onclick=()=>{fields().forEach(el=>{el.value=el.dataset.init});paintDirty();view();msg('',true)};
   form.addEventListener('input',()=>view());form.addEventListener('change',()=>view());
   window.addEventListener('beforeunload',ev=>{if(!window.__rlSaved&&dirty().length){ev.preventDefault();ev.returnValue=''}});
   document.addEventListener('keydown',ev=>{const t=$('tab-rules');if((ev.ctrlKey||ev.metaKey)&&ev.key.toLowerCase()==='s'&&t&&!t.classList.contains('hidden')&&dirty().length){ev.preventDefault();saveAll()}});
  }
  const hdr=document.querySelector('header');if(hdr)document.documentElement.style.setProperty('--hdr',hdr.offsetHeight+'px');
  applyFilter();view();
  fetch('/admin/api/rules/check').then(r=>r.json()).then(j=>{RL.base=new Set((j.problems||[]).map(key));
   const box=$('rlChkOut');if(box&&!box.innerHTML&&(j.problems||[]).some(p=>p.level!=='info'))showProblems(j.problems.filter(p=>p.level!=='info'),box)}).catch(()=>{});
 }
 const _rf=renderForm;
 renderForm=function(){_rf.apply(this,arguments);enhance()};
})();
</script>"""

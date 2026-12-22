'use strict';
const API='/api/v1/training-requests', $=s=>document.querySelector(s);
const stages={draft:'Черновик',manager_review:'На согласовании',revision:'Доработка',parallel_review:'Проверки',checked:'Проверки завершены',scheduled:'Запланировано',completed:'Завершено',rejected:'Отказано',cancelled:'Отменено',expired:'Срок истёк'};
const roleNames={employee:'Сотрудник',manager:'Руководитель',hr:'HR-отдел',center:'Учебный центр',system:'Система'};
const actorNames={employee:'Алексей Морозов',manager:'Марина Волкова',hr:'Елена Соколова',center:'Иван Белов',system:'Система'};
const queue={employee:['draft','revision'],manager:['manager_review'],hr:['parallel_review','scheduled'],center:['parallel_review'],system:['manager_review','checked']};
const labels={create:'Создать заявку',submit:'Отправить на согласование',approve:'Согласовать',request_revision:'Вернуть на доработку',resubmit:'Повторно отправить',reject:'Отклонить',cancel:'Отменить заявку',expire:'Закрыть по сроку',check_eligibility:'Проверить соответствие',check_availability:'Ответить о наличии мест',schedule:'Подтвердить запись',reject_checks:'Закрыть с отказом',complete:'Завершить обучение'};
const terminal=['completed','rejected','cancelled','expired'];
let view='all', currentId=null, offset=0, filter={status:'',department:'',from:'',to:''}, total=0, requestGeneration=0, toastTimer;
const PAGE=10;
const esc=v=>String(v??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
const role=()=>$('#role').value;
const money=v=>Number(v).toLocaleString('ru-RU',{maximumFractionDigits:2})+' руб.';
const date=v=>v?new Date(v.length===10?v+'T00:00:00':v).toLocaleDateString('ru-RU'):'—';
const timestamp=v=>new Date(v).toLocaleString('ru-RU',{dateStyle:'short',timeStyle:'short'});
const status=s=>'<span class="status '+esc(s)+'">'+esc(stages[s]||s)+'</span>';
async function api(path,{method='GET',body}={}){
  const headers={'X-Role':role(),'X-Actor':encodeURIComponent($('#actor').value.trim())};
  if(body!==undefined)headers['Content-Type']='application/json';
  const response=await fetch(path,{method,headers,body:body===undefined?undefined:JSON.stringify(body)});
  const value=await response.json();
  if(!response.ok)throw new Error(response.status+' · '+(value.detail||'Не удалось выполнить запрос'));
  return value;
}
function toast(text,bad=false){const t=$('#toast');t.textContent=text;t.className='on'+(bad?' bad':'');clearTimeout(toastTimer);toastTimer=setTimeout(()=>t.className='',4300)}
function active(nav){document.querySelectorAll('.nav-item').forEach(n=>n.classList.remove('active'));$('#nav-'+nav)?.classList.add('active')}
async function health(){try{await api('/health');$('#health-dot').className='dot ok';$('#health-label').textContent='База данных подключена'}catch{$('#health-dot').className='dot bad';$('#health-label').textContent='Нет подключения к БД'}}
function query(statuses=[],lim=PAGE,off=offset,withFilter=true){
  const p=new URLSearchParams({limit:String(lim),offset:String(off)});
  statuses.forEach(s=>p.append('status',s));
  if(withFilter){if(filter.department)p.set('department',filter.department.trim());if(filter.from)p.set('created_from',filter.from+'T00:00:00Z');if(filter.to)p.set('created_to',filter.to+'T23:59:59Z')}
  return API+'?'+p;
}
function loadView(next){view=next;currentId=null;offset=0;filter={status:'',department:'',from:'',to:''};active(next);if(next==='flow')renderFlow();else renderList()}
async function stats(){
  const [all,progress,done,wait]=await Promise.all([
    api(query([],1,0,false)),api(query(['manager_review','revision','parallel_review','checked','scheduled'],1,0,false)),
    api(query(['completed'],1,0,false)),api(query(queue[role()],1,0,false))
  ]);
  $('#queue-count').textContent=wait.total;
  return [all.total,progress.total,done.total,wait.total];
}
function metric(name,count,note,mark,key,emph=false){return '<button class="metric '+(emph?'emphasis':'')+'" data-metric="'+key+'"><span class="metric-name">'+name+'</span><strong>'+count+'</strong><small>'+note+'</small><span class="mark">'+mark+'</span></button>'}
async function renderList(){
 const token=++requestGeneration;$('#breadcrumb').textContent=view==='queue'?'Моя очередь':'Заявки';$('#content').innerHTML='<div class="loading">Загружаем журнал заявок...</div>';
 try{
  const chosen=filter.status==='active'?['manager_review','revision','parallel_review','checked','scheduled']:filter.status?[filter.status]:(view==='queue'?queue[role()]:[]);
  const [data,s]=await Promise.all([api(query(chosen)),stats()]);
  if(token!==requestGeneration)return;total=data.total;
  const isQueue=view==='queue';const opts=(!isQueue?'<option value="active" '+(filter.status==='active'?'selected':'')+'>В работе</option>':'')+(isQueue?queue[role()]:Object.keys(stages)).map(k=>'<option value="'+k+'" '+(filter.status===k?'selected':'')+'>'+stages[k]+'</option>').join('');
  $('#content').innerHTML='<div class="title-row"><div><div class="eyebrow">Обучение и развитие</div><h1>'+(isQueue?'Моя очередь':'Заявки на обучение')+'</h1><p>'+(isQueue?'Заявки на этапах, относящихся к роли «'+esc(roleNames[role()])+'»':'Управляйте согласованием, проверками и записью сотрудников на курсы.')+'</p></div><button class="button primary" id="new" '+(role()!=='employee'?'disabled title="Создание доступно сотруднику"':'')+'>＋ Новая заявка</button></div>'+
   '<div class="metrics">'+metric('Всего заявок',s[0],'В журнале','▤','all',true)+metric('В работе',s[1],'Активные этапы','◷','progress')+metric('Завершено',s[2],'Успешно прошли курс','✓','completed')+metric('Моя очередь',s[3],roleNames[role()],'→','queue')+'</div>'+
   '<section class="panel"><div class="panel-head"><h2>Журнал заявок</h2><span>Найдено: '+data.total+'</span></div><form class="filters" id="filters"><label>Статус<select name="status"><option value="">Все статусы</option>'+opts+'</select></label><label>Отдел<input name="department" placeholder="Точное название" value="'+esc(filter.department)+'"></label><label>Создано с<input type="date" name="from" value="'+esc(filter.from)+'"></label><label>По<input type="date" name="to" value="'+esc(filter.to)+'"></label><button class="button ghost">Найти</button><button class="button ghost" type="button" id="reset">Сбросить</button></form>'+
   '<div class="table-wrap"><table><thead><tr><th>Заявка / курс</th><th>Сотрудник</th><th>Стоимость</th><th>Дата начала</th><th>Статус</th><th></th></tr></thead><tbody>'+
   (data.items.length?data.items.map(i=>'<tr tabindex="0" data-id="'+i.id+'"><td><span class="main-cell">'+esc(i.course)+'</span><span class="minor">'+esc(i.number)+'</span></td><td><span class="main-cell">'+esc(i.employee)+'</span><span class="minor">'+esc(i.department)+'</span></td><td class="money">'+money(i.cost)+'</td><td>'+date(i.start_date)+'</td><td>'+status(i.status)+'</td><td>›</td></tr>').join(''):'<tr><td colspan="6" class="empty">Заявки не найдены. Измените фильтры или создайте новую заявку.</td></tr>')+
   '</tbody></table></div><div class="pager"><span>'+(data.total?offset+1+'–'+Math.min(offset+PAGE,data.total)+' из '+data.total:'0 записей')+'</span><div><button class="button ghost" id="prev" '+(!offset?'disabled':'')+'>‹ Назад</button> <button class="button ghost" id="next" '+(offset+PAGE>=data.total?'disabled':'')+'>Вперёд ›</button></div></div></section>';
  $('#new').onclick=()=>requestModal();$('#filters').onsubmit=e=>{e.preventDefault();filter=Object.fromEntries(new FormData(e.target));offset=0;renderList()};$('#reset').onclick=()=>loadView(view);$('#prev').onclick=()=>{offset-=PAGE;renderList()};$('#next').onclick=()=>{offset+=PAGE;renderList()};
  document.querySelectorAll('tr[data-id]').forEach(row=>{row.onclick=()=>renderDetail(row.dataset.id);row.onkeydown=e=>{if(e.key==='Enter')row.click()}});
  document.querySelectorAll('[data-metric]').forEach(btn=>btn.onclick=()=>{const key=btn.dataset.metric;if(key==='queue')loadView('queue');else if(key==='all')loadView('all');else{view='all';active('all');offset=0;filter={status:key==='completed'?'completed':'',department:'',from:'',to:''};if(key==='progress'){view='progress';renderProgress()}else renderList()}});
 }catch(e){if(token===requestGeneration)$('#content').innerHTML='<div class="panel empty">'+esc(e.message)+'<p><button class="button ghost" id="retry">Повторить</button></p></div>';$('#retry')?.addEventListener('click',renderList)}
}
async function renderProgress(){ // route through list with an active-work filter
 view='all';filter.status='active';renderList();
}
function field(name,val,full=false){return '<div class="'+(full?'full':'')+'"><div class="field-name">'+name+'</div><div class="field-value">'+val+'</div></div>'}
function checkResult(v,positive){return v==null?'<span class="status">Ожидается</span>':'<span class="status '+(positive?'completed':'rejected')+'">'+(positive?'Положительно':'Отрицательно')+'</span>'}
function stepper(i){const phases=['Черновик','Согласование','Две проверки','Запись','Завершение'];const idx={draft:0,manager_review:1,revision:1,parallel_review:2,checked:2,scheduled:3,completed:4}[i.status];return '<div class="progress">'+phases.map((s,j)=>'<div class="step '+(idx==null?'':j===idx?'current':j<idx?'done':'')+'">'+(idx!=null&&j<idx?'✓ ':'')+s+'</div>').join('')+'</div>'}
async function renderDetail(id){
 const token=++requestGeneration;currentId=id;$('#breadcrumb').textContent='Карточка заявки';$('#content').innerHTML='<div class="loading">Загружаем карточку...</div>';
 try{const [i,actions,history]=await Promise.all([api(API+'/'+id),api(API+'/'+id+'/actions'),api(API+'/'+id+'/history')]);if(token!==requestGeneration)return;
 const ratio=100*Number(i.cost)/Number(i.budget);
 const fields=field('Сотрудник',esc(i.employee))+field('Подразделение',esc(i.department))+field('Учебный центр',esc(i.training_center))+field('Начало / длительность',date(i.start_date)+' · '+i.duration_hours+' ч')+field('Стоимость',money(i.cost))+field('Лимит бюджета',money(i.budget)+'<div class="budget-track '+(ratio>100?'over':'')+'"><span style="width:'+Math.min(ratio,100)+'%"></span></div>')+field('Обоснование обучения',esc(i.reason),true);
 $('#content').innerHTML='<button class="back" id="back">← К журналу</button><div class="detail-top"><span class="eyebrow">'+esc(i.number)+'</span>'+status(i.status)+'</div><h1 class="detail-title">'+esc(i.course)+'</h1><p class="detail-sub">Создана '+timestamp(i.created_at)+' · Обновлена '+timestamp(i.updated_at)+'</p>'+stepper(i)+
 '<div class="detail-grid"><div class="stack"><section class="panel"><div class="panel-head"><h2>Данные заявки</h2></div><div class="fields">'+fields+'</div></section><section class="panel"><div class="panel-head"><h2>Параллельные проверки</h2><span>'+([i.hr_result,i.center_result].filter(v=>v!==null).length)+'/2</span></div><div class="checks"><div class="check"><div><strong>HR-отдел</strong><br><small>Соответствие программы</small></div>'+checkResult(i.hr_result,i.hr_result==='eligible')+'</div><div class="check"><div><strong>Учебный центр</strong><br><small>Наличие мест</small></div>'+checkResult(i.center_result,i.center_result==='available')+'</div></div></section></div>'+
 '<div class="stack"><section class="panel"><div class="panel-head"><h2>Доступные действия</h2></div><div class="action-list"><p class="action-note">Роль: '+roleNames[role()]+'</p>'+
 (actions.length?actions.map(a=>'<button class="button '+(['reject','cancel','expire','reject_checks'].includes(a.code)?'danger':'primary')+'" data-action="'+a.code+'">'+esc(a.label)+'</button>').join(''):'<p class="hint">'+(terminal.includes(i.status)?'Заявка закрыта. Переходы из конечного состояния отсутствуют.':'У выбранной роли нет действий на этом этапе.')+'</p>')+'</div></section>'+
 '<section class="panel"><div class="panel-head"><h2>История</h2><span>'+history.length+' событий</span></div><div class="timeline">'+history.slice().reverse().map(h=>'<div class="event"><b>'+esc(labels[h.action]||h.action)+'</b><p>'+esc(h.actor)+' · '+esc(roleNames[h.actor_role])+'</p><p>'+esc(h.from_status?stages[h.from_status]:'Создание')+' → '+esc(stages[h.to_status])+'</p>'+(h.comment?'<p class="event-comment">'+esc(h.comment)+'</p>':'')+'<time>'+timestamp(h.occurred_at)+'</time></div>').join('')+'</div></section></div></div>';
 $('#back').onclick=()=>{currentId=null;renderList()};document.querySelectorAll('[data-action]').forEach(b=>b.onclick=()=>actionModal(i,actions.find(a=>a.code===b.dataset.action)));
 }catch(e){if(token===requestGeneration){$('#content').innerHTML='<div class="panel empty">'+esc(e.message)+'</div>';toast(e.message,true)}}
}
const formFields=[['employee','ФИО сотрудника','text'],['department','Подразделение','text'],['course','Название программы','text'],['training_center','Учебный центр','text'],['cost','Стоимость, руб.','number'],['budget','Лимит бюджета, руб.','number'],['start_date','Дата начала','date'],['duration_hours','Продолжительность, ч','number'],['reason','Обоснование обучения','textarea']];
function formInput([key,label,type],val=''){return '<label class="'+(type==='textarea'?'full':'')+'">'+label+(type==='textarea'?'<textarea name="'+key+'" required maxlength="2000">'+esc(val)+'</textarea>':'<input name="'+key+'" type="'+type+'" required '+(type==='number'?'min="'+(key==='duration_hours'?'1':'0.01')+'" step="'+(key==='duration_hours'?'1':'0.01')+'"':'maxlength="180"')+' value="'+esc(val)+'">')+'</label>'}
function openModal(kicker,title,body,submit,fn){$('#modal-kicker').textContent=kicker;$('#modal-title').textContent=title;$('#modal-body').innerHTML=body+'<div id="form-error" class="form-error"></div>';$('#modal-submit').textContent=submit;$('#modal-submit').disabled=false;$('#modal-form').onsubmit=async e=>{e.preventDefault();$('#modal-submit').disabled=true;$('#form-error').textContent='';try{await fn(Object.fromEntries(new FormData(e.target)));$('#modal').close()}catch(err){$('#form-error').textContent=err.message}finally{$('#modal-submit').disabled=false}};$('#modal').showModal()}
function requestModal(){openModal('Новая заявка','Запланировать обучение','<div class="form-grid">'+formFields.map(f=>formInput(f,f[0]==='employee'?$('#actor').value:'')).join('')+'</div>','Создать заявку',async values=>{values.duration_hours=Number(values.duration_hours);const item=await api(API,{method:'POST',body:values});toast('Заявка создана');renderDetail(item.id)})}
function actionModal(i,a){let fields='';if(a.code==='resubmit')fields=formFields.map(f=>formInput(f,i[f[0]])).join('');if(a.fields.includes('hr_result'))fields+='<label class="full">Результат HR<select name="hr_result" required><option value="eligible">Соответствует</option><option value="ineligible">Не соответствует</option></select></label>';if(a.fields.includes('center_result'))fields+='<label class="full">Результат учебного центра<select name="center_result" required><option value="available">Места есть</option><option value="unavailable">Мест нет</option></select></label>';fields+='<label class="full">Комментарий<textarea name="comment" maxlength="2000" placeholder="Дополнительная информация"></textarea></label>';openModal(i.number,a.label,'<p class="hint">'+esc(a.description)+'</p><div class="form-grid">'+fields+'</div>','Подтвердить',async values=>{if(values.duration_hours)values.duration_hours=Number(values.duration_hours);if(!values.comment)delete values.comment;await api(API+'/'+i.id+'/actions/'+a.code,{method:'POST',body:values});toast('Действие выполнено');renderDetail(i.id);stats().catch(()=>{})})}
function renderFlow(){++requestGeneration;$('#breadcrumb').textContent='Схема процесса';$('#content').innerHTML='<div class="title-row"><div><div class="eyebrow">Модель состояний</div><h1>Как проходит заявка</h1><p>Действия определяются выбранной ролью и текущим статусом.</p></div></div><div class="flow-cards">'+[['Сотрудник','Создаёт черновик, направляет его руководителю, дорабатывает или отменяет.'],['Руководитель','Согласует при стоимости не выше бюджета; возвращает на доработку или отказывает.'],['HR и учебный центр','Независимо фиксируют соответствие программы и наличие мест. Статус меняется только после обоих ответов.'],['Система','Подтверждает запись при двух положительных результатах или закрывает с отказом. Имитирует таймер согласования 3 дня.'],['HR-отдел','Фиксирует прохождение запланированного курса.'],['Конечные исходы','Завершено, отказано, отменено, срок истёк. Из них нет переходов.']].map(([t,d])=>'<article class="panel flow-card"><h3>'+t+'</h3><p>'+d+'</p></article>').join('')+'</div>'}
$('#nav-all').onclick=()=>loadView('all');$('#nav-queue').onclick=()=>loadView('queue');$('#nav-flow').onclick=()=>loadView('flow');$('#role').onchange=()=>{$('#actor').value=actorNames[role()];if(currentId)renderDetail(currentId);else if(view==='flow')renderFlow();else {filter.status='';offset=0;renderList()}stats().catch(()=>{})};$('#close-modal').onclick=$('#cancel-modal').onclick=()=>$('#modal').close();
health();renderList();setInterval(health,30000);

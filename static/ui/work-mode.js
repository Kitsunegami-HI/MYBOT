/* 工作模式独立入口：普通聊天不会调用任务 API。 */
let workSelected = null, workBusy = false, workConfigured = false, workRefreshing = false, workDraft = false;
const workTerminal = new Set(['completed','needs_attention','failed','cancelled']);
const workStatus = {queued:'已排队',planning:'规划中',running:'执行中',verifying:'复核中',completed:'已完成',needs_attention:'需要检查',failed:'执行失败',cancelled:'已取消'};
let workSceneState={status:'idle',goal:'',steps:0,tools:0,configured:false},workSceneModel='',workSceneTimer,workSceneView='wide';
let workActionPreview=false,workActionTimer;
let workSceneBasic=false,workSceneGeneration=0;

function workSceneCommand(command,extra={}){
    document.getElementById('workSceneFrame')?.contentWindow?.postMessage({type:'mybot-viewer-command',command,...extra},location.origin);
}
async function syncWorkSceneModel(path=activeModelPath,force=false){
    const frame=document.getElementById('workSceneFrame');if(!frame)return;
    const model=path||'/static/vrm/Chocolat.vrm';
    if(currentTab!=='work'&&!frame.getAttribute('src'))return;
    if(workSceneModel===model&&!force)return;
    workSceneModel=model;
    const generation=++workSceneGeneration;
    document.getElementById('workStudio').dataset.sceneState='loading';
    document.getElementById('workSceneMessage').textContent='正在布置工作场景…';
    let unity=false;
    if(!workSceneBasic){
        try{const response=await apiFetch('/api/work/scene');unity=response.ok&&(await response.json()).ready;}
        catch(error){/* The basic scene remains usable while a build is unavailable. */}
    }
    if(generation!==workSceneGeneration)return;
    document.getElementById('workStudio').dataset.engine=unity?'unity':'basic';
    frame.src=(unity?'/unity-scene?model=':'/work-scene?embed=1&scene=work&model=')+encodeURIComponent(model);
    clearTimeout(workSceneTimer);workSceneTimer=setTimeout(()=>{
        document.getElementById('workStudio').dataset.sceneState='error';
        document.getElementById('workSceneMessage').textContent='场景加载超时，可重试或检查人物模型设置。';
    },unity?180000:45000);
}
function setWorkSceneActive(active){
    if(active)syncWorkSceneModel();
    else stopWorkActionPreview();
    workSceneCommand('pause',{enabled:!active||document.hidden});
}
function updateWorkScene(task){
    workSceneState={id:task?.id||'',status:task?.status||'idle',goal:task?.goal||'',phase:task?.phase||'',plan:task?.plan||[],steps:task?.plan?.length||0,tools:task?.tool_calls||0,events:task?.events||[],verification:task?.verification||null,error:task?.error||'',configured:workConfigured};
    const studio=document.getElementById('workStudio');studio.dataset.workStatus=workSceneState.status;
    document.getElementById('workSceneTaskStatus').textContent=workStatus[workSceneState.status]||'待命';
    document.getElementById('workSceneGoal').textContent=workSceneState.goal||'等待你的下一个目标';
    const active=['queued','planning','running','verifying'].includes(workSceneState.status);
    if(active&&workActionPreview)stopWorkActionPreview();
    document.getElementById('workActionPreview').disabled=active;
    document.getElementById('workSceneSummary').textContent=workActionPreview?'动作预览中 · 不会创建任务':task?`${workSceneState.steps} 个计划步骤 · ${workSceneState.tools} 次工具调用`:workConfigured?'子 AI 已就绪，可以开始工作':'配置子 AI 后即可开始任务';
    workSceneCommand('work-state',{state:workSceneState});
}
function setWorkSceneView(view){
    workSceneView=view==='close'?'close':'wide';
    workSceneCommand('view',{view});
    document.querySelectorAll('[data-work-view]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.workView===view)));
}
function retryWorkScene(){workSceneBasic=false;syncWorkSceneModel(activeModelPath,true);}
function useWorkBasicScene(){workSceneBasic=true;syncWorkSceneModel(activeModelPath,true);}
function stopWorkActionPreview(){
    workActionPreview=false;clearTimeout(workActionTimer);
    const button=document.getElementById('workActionPreview');if(button){button.textContent='预览动作';button.setAttribute('aria-pressed','false');}
    workSceneCommand('preview-action',{enabled:false});
}
function toggleWorkActionPreview(){
    if(workActionPreview){stopWorkActionPreview();updateWorkSceneViewSummary();return;}
    workActionPreview=true;
    const button=document.getElementById('workActionPreview');button.textContent='停止预览';button.setAttribute('aria-pressed','true');
    document.getElementById('workSceneSummary').textContent='动作预览中 · 不会创建任务';
    workSceneCommand('preview-action',{enabled:true});
    workActionTimer=setTimeout(()=>{stopWorkActionPreview();updateWorkSceneViewSummary();},18000);
}
function updateWorkSceneViewSummary(){
    document.getElementById('workSceneSummary').textContent=workSceneState.goal?`${workSceneState.steps} 个计划步骤 · ${workSceneState.tools} 次工具调用`:workConfigured?'子 AI 已就绪，可以开始工作':'配置子 AI 后即可开始任务';
}
function focusWorkGoal(){newWorkTask();document.getElementById('workGoal').scrollIntoView({block:'center',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});}
window.addEventListener('message',event=>{
    const frame=document.getElementById('workSceneFrame');
    if(event.origin!==location.origin||event.source!==frame?.contentWindow||event.data?.type!=='mybot-viewer')return;
    if(event.data.state==='vmc')return;
    const state=event.data.state;
    if(state==='ready'||state==='error')clearTimeout(workSceneTimer);
    document.getElementById('workStudio').dataset.sceneState=state;
    document.getElementById('workSceneMessage').textContent=event.data.message;
    if(state==='ready'){workSceneCommand('work-state',{state:workSceneState});workSceneCommand('view',{view:workSceneView});workSceneCommand('preview-action',{enabled:workActionPreview});workSceneCommand('pause',{enabled:document.hidden||currentTab!=='work'});workSceneCommand('reduced-motion',{enabled:matchMedia('(prefers-reduced-motion: reduce)').matches});}
});
document.addEventListener('visibilitychange',()=>workSceneCommand('pause',{enabled:document.hidden||currentTab!=='work'}));

function workElement(tag, className, text){
    const element=document.createElement(tag);if(className)element.className=className;
    if(text!==undefined)element.textContent=text;return element;
}
async function refreshWork(){
    if(workRefreshing)return;workRefreshing=true;
    try{
        const response=await apiFetch('/api/work/tasks'),data=await response.json();
        workConfigured=data.enabled&&data.configured;
        const notice=document.getElementById('workConfigNotice');notice.hidden=workConfigured;
        document.getElementById('workConfigMessage').textContent=data.enabled?'请先配置子 AI 的工作模型与 API Key，并重新加载配置。':'工作模式已在配置文件中关闭。';
        document.getElementById('workWorkerModel').textContent='子 AI 工作模型：'+(data.executor?.model||'未配置');
        document.getElementById('workSubmit').disabled=!workConfigured||workBusy;
        const list=document.getElementById('workTaskList'),focused=document.activeElement?.dataset.workTask;
        list.replaceChildren();
        if(!data.tasks.length)list.append(workElement('p','work-muted','还没有任务，写下一个目标开始。'));
        if(!workSelected&&!workDraft&&data.tasks.length)workSelected=data.tasks[0].id;
        for(const task of data.tasks){
            const button=workElement('button','work-task'+(task.id===workSelected?' selected':''));
            button.type='button';button.dataset.workTask=task.id;button.setAttribute('aria-pressed',String(task.id===workSelected));
            button.append(workElement('strong','',task.goal),workElement('span','work-task-meta',workStatus[task.status]||task.status));
            button.onclick=()=>{workDraft=false;workSelected=task.id;refreshWork();};list.append(button);
        }
        if(focused)list.querySelector(`[data-work-task="${CSS.escape(focused)}"]`)?.focus({preventScroll:true});
        if(workSelected){
            const response=await apiFetch('/api/work/tasks/'+encodeURIComponent(workSelected));
            renderWorkTask(await response.json());
        }else updateWorkScene();
    }finally{workRefreshing=false;}
}
function renderWorkTask(task){
    updateWorkScene(task);
    document.getElementById('workEmpty').hidden=true;document.getElementById('workTaskContent').hidden=false;
    document.getElementById('workTaskTitle').textContent=task.goal;
    const badge=document.getElementById('workTaskStatus');badge.textContent=workStatus[task.status]||task.status;badge.dataset.status=task.status;
    const cancel=document.getElementById('workCancel');cancel.hidden=workTerminal.has(task.status);cancel.disabled=false;
    const phases=['planning','execution','verification','finished'];
    document.querySelectorAll('.work-phase').forEach((element,index)=>{
        element.classList.toggle('current',phases.indexOf(task.phase)===index);
        element.classList.toggle('done',phases.indexOf(task.phase)>index);
    });
    const plan=document.getElementById('workPlan');plan.replaceChildren();
    if(!task.plan.length)plan.append(workElement('li','work-muted','等待模型生成任务计划…'));
    for(const step of task.plan)plan.append(workElement('li','',step));
    const events=document.getElementById('workEvents'),nearBottom=events.scrollHeight-events.scrollTop-events.clientHeight<60;
    events.replaceChildren();
    for(const event of task.events){
        const row=workElement('article','work-event');
        const header=workElement('div','work-event-heading');
        header.append(workElement('span','',event.tool||({phase:'进度',plan:'计划',check:'文件检查',finished:'结果',error:'异常',cancelled:'取消',context:'上下文'}[event.kind]||'任务')),
            workElement('time','',new Date(event.time*1000).toLocaleTimeString('zh-CN',{hour12:false})));
        row.append(header);
        if(event.kind==='tool_result'||event.kind==='check'){
            const details=workElement('details','work-observation');
            details.append(workElement('summary','',event.ok?'查看工具结果':'查看需要检查的结果'),workElement('pre','',event.text));row.append(details);
        }else row.append(workElement('p','',event.text));
        events.append(row);
    }
    if(nearBottom)events.scrollTop=events.scrollHeight;
    const executor=task.executor?.role==='sub_ai'?'子 AI · '+task.executor.model:task.executor?.model||'历史任务未记录执行模型';
    document.getElementById('workRunMeta').textContent=`${executor} / ${task.rounds} 轮执行 / ${task.tool_calls} 次工具调用 / ${task.tokens} tokens`;
    const result=document.getElementById('workResult');result.hidden=!task.result&&!task.error;
    document.getElementById('workResultText').textContent=task.result||task.error;
    const verification=document.getElementById('workVerification');verification.hidden=!task.verification;
    if(task.verification){
        verification.dataset.passed=String(task.verification.passed);
        document.getElementById('workVerificationText').textContent=(task.verification.passed?'复核通过：':'需要检查：')+task.verification.summary;
        document.getElementById('workVerificationMethod').textContent=task.verification.method;
    }
    const artifacts=document.getElementById('workArtifacts');artifacts.replaceChildren();
    for(const artifact of task.artifacts){
        const link=workElement('a','work-artifact',artifact.path+(artifact.verified?' · 格式检查通过':' · 尚未通过检查'));
        link.href='/api/work/tasks/'+encodeURIComponent(task.id)+'/artifacts/'+artifact.path.split('/').map(encodeURIComponent).join('/');
        link.setAttribute('download','');artifacts.append(link);
    }
}
async function startWork(event){
    event.preventDefault();if(workBusy||!workConfigured)return;
    const input=document.getElementById('workGoal'),goal=input.value.trim();if(!goal)return;
    workBusy=true;const button=document.getElementById('workSubmit');button.disabled=true;button.textContent='正在创建';
    try{
        const response=await apiFetch('/api/work/tasks',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:'work',goal})});
        const task=await response.json();workDraft=false;workSelected=task.id;input.value='';await refreshWork();
    }catch(error){showToast(error.message||'创建任务失败');}
    finally{workBusy=false;button.disabled=!workConfigured;button.textContent='开始任务';}
}
async function cancelWork(){
    if(!workSelected)return;document.getElementById('workCancel').disabled=true;
    try{await apiFetch('/api/work/tasks/'+encodeURIComponent(workSelected)+'/cancel',{method:'POST'});await refreshWork();}
    catch(error){showToast(error.message);document.getElementById('workCancel').disabled=false;}
}
function newWorkTask(){
    workDraft=true;workSelected=null;document.getElementById('workTaskContent').hidden=true;document.getElementById('workEmpty').hidden=false;
    updateWorkScene();
    document.getElementById('workGoal').focus();
}
function openWorkModelConfig(){
    switchTab('config');document.getElementById('configSearch').value='';filterConfig('');
    const input=document.getElementById('llm_sub_model'),section=input.closest('details');
    if(section)section.open=true;input.scrollIntoView({block:'center'});input.focus({preventScroll:true});
}
setInterval(()=>{if(currentTab==='work'&&!document.hidden)poll(refreshWork);},1500);

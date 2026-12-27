// The chat selection belongs to this page, never to the whole server.
window.personStudio = (() => {
    const $ = id => document.getElementById('person'+id);
    const live = document.getElementById('airPerson');
    const views = new Map();
    let catalog, current = 'default', editing = '', before = 0;
    const profile = key => catalog?.profiles.find(p => p.key === key);
    const node = (tag,text) => {
        const el = document.createElement(tag);
        el.textContent = text;
        return el;
    };
    function chips(el,labels) {
        el.replaceChildren(...labels.map(label => node('span',label)));
    }
    function describe() {
        const p = profile(current);
        if (!p) return;
        $('Name').textContent = p.name;
        $('Style').textContent = p.example ? p.style + ' · ' + catalog.tones[p.tone] : p.style;
        chips($('ChatTools'), p.chat.length ? p.chat : ['仅对话']);
        chips($('LiveTools'), p.private ? ['仅限私聊'] : ['交流','倾听',...p.live]);
    }
    function switchTo(key) {
        if (key !== current) {
            pause();
            $('Initiative').checked=false;
            $('Studio').open=$('Mind').open=false;
            $('Works').replaceChildren();
            $('Paper').textContent=$('Samples').textContent=$('Heartbeat').textContent=$('Budget').textContent='';
            $('Paper').hidden=$('Samples').hidden=$('Wake').disabled=true;
            $('Formula').value='sin(x*pi/8)';
            const box = document.getElementById('chatBox'), input = document.getElementById('chatInput');
            views.set(current,{lines:[...box.childNodes],draft:input.value});
            current=key;
            const view = views.get(key);
            box.replaceChildren(...(view?.lines || []));
            input.value = view?.draft || '';
            if (!view) {
                const welcome=node('div','');
                welcome.className='chat-empty';
                welcome.append(node('h3',profile(key).name),node('p',profile(key).style));
                box.append(welcome);
            }
            box.scrollTop = box.scrollHeight;
        }
        $('Select').value=key;
        describe();
    }
    const request = async (path='',data,method='POST') => {
        const response = await apiFetch('/api/personas'+path, data === undefined ? {} : {
            method, headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)
        });
        return response.json();
    };
    async function reload(key=current) {
        const selected = live.value;
        catalog=await request();
        for (const list of [$('Select'),live]) {
            list.replaceChildren(...catalog.profiles.filter(p=>list!==live||!p.private)
                .map(p=>new Option(p.name,p.key)));
        }
        if (profile(selected) && !profile(selected).private) live.value=selected;
        switchTo(key);
        window.liveStudio?.syncPersona();
    }
    function guard(fn) {
        return async e=>{
            e.preventDefault();
            const btn=e.currentTarget.tagName==='FORM'? e.currentTarget.querySelector('[type=submit]') : e.currentTarget;
            btn.disabled=true;
            $('Feedback').textContent='';
            try { await fn(); }
            catch(err) { if($('Dialog').open) $('Feedback').textContent=err.message; else showToast(err.message); }
            finally { btn.disabled=false; }
        };
    }
    function open(edit) {
        $('Feedback').textContent='';
        $('Heading').textContent=edit ? editing ? '编辑人格' : '新建人格' : '人格与记忆';
        $('Edit').hidden=!edit;
        $('Diary').hidden=edit;
        if (!$('Dialog').open) $('Dialog').showModal();
        $('Dialog').scrollTop=0;
    }
    function editor(key) {
        editing=key;
        const p=profile(key);
        $('Label').value=p?.name||'';
        $('Prompt').value=p?.style||'';
        $('Speech').replaceChildren(new Option('按性格自动选择','auto'),
            ...Object.entries(catalog.tones).map(([id,label])=>new Option(label,id)));
        $('Speech').value=p?.speech||'auto';
        $('Private').checked=!!p?.private;
        $('Private').disabled=!!p;
        $('Options').replaceChildren();
        $('Show').replaceChildren();
        for (const [id,name] of Object.entries(catalog.tools)) {
            const label=node('label',''), input=document.createElement('input');
            label.className='person-check';
            input.type='checkbox'; input.value=id; input.name='tool';
            input.checked=!!p?.tools.includes(id);
            label.append(input,document.createTextNode(name));
            $(['poll','prompt'].includes(id)?'Show':'Options').append(label);
        }
        $('Private').onchange();
        open(true);
        $('Label').focus();
    }
    async function diary(append=false) {
        const p=profile(current);
        const data=await request('/'+p.key+'/diary?before='+(append?before:0));
        if(p.key!==current)return;
        $('Owner').textContent=p.name+(p.private?' · 成年私聊':'');
        $('Change').hidden=!p.custom;
        $('Bio').textContent=p.style;
        $('Example').textContent=p.example ? catalog.tones[p.tone]+' · 被夸时「'+p.example+'」' : '';
        chips($('Access'),[...p.chat,...p.live].length?[...p.chat,...p.live]:['仅对话']);
        $('Growth').replaceChildren();
        for(const [kind,score] of Object.entries(data.growth)) {
            const row=node('div',''), meter=document.createElement('meter');
            meter.max=100; meter.value=score;
            meter.setAttribute('aria-label',catalog.experiences[kind][1]);
            row.append(node('span',catalog.experiences[kind][1]),meter,node('b',score));
            $('Growth').append(row);
        }
        $('Add').hidden=!p.custom;
        if(!p.custom)$('Growth').append(node('small','内置人格保持原设。新建人格后可记录成长。'));
        if(!append){
            $('Studio').hidden=!p.custom&&p.key!=='default';
            renderMind(p,data.thoughts||[]);
            renderReader(p);
            $('Reader').hidden=!p.tools.includes('read');
            if ($('Reader').dataset.owner!==current) {
                $('Reader').dataset.owner=current;
                $('Reader').open=false;
                $('Reaction').textContent=$('Passage').value='';
                $('BookType').replaceChildren(...['books','romance',...(p.private?['adult']:[])]
                    .map(key=>new Option(catalog.experiences[key][0].replace('阅读了',''),key)));
            }
            const previous=$('Kind').value;
            $('Kind').replaceChildren(...Object.entries(catalog.experiences)
                .filter(([key])=>key!=='adult'||p.private)
                .map(([key,[label,trait]])=>new Option(label+' · '+trait,key)));
            if([...$('Kind').options].some(o=>o.value===previous))$('Kind').value=previous;
            $('Amount').value='1';
            $('Events').replaceChildren();
            if(!data.events.length)$('Events').append(node('p','还没有经历。'));
        }
        for(const e of data.events) {
            before=e.id;
            const row=node('div','');
            const action=e.kind==='adult' && e.actor!==current ? '阅读了私人作品' : e.action;
            row.append(node('b',e.name),node('span',action+' × '+e.amount),
                node('time',new Date(e.created.replace(' ','T')+'Z').toLocaleDateString()));
            if(e.actor===current){
                const undo=node('button','撤回');
                undo.className='btn sm ghost';
                undo.onclick=guard(async()=>{
                    await request('/'+p.key+'/diary/'+e.id,{},'DELETE');
                    await diary();
                    $('Feedback').textContent='已撤回，成长值已重新计算。';
                });
                row.append(undo);
            }
            $('Events').append(row);
        }
        $('More').hidden=data.events.length<30;
    }
    let space=null, sequence=0, quietSince=Date.now(), initiative=null;
    function pause() {
        quietSince=Date.now();
        initiative?.abort();
    }
    function canSpeak(){
        return $('Initiative').checked && profile(current)?.custom && !document.hidden && document.hasFocus()
            && currentTab==='chat' && !chatBusy && !$('Dialog').open && !document.getElementById('chatInput').value.trim();
    }
    $('Initiative').onchange=pause;
    document.getElementById('chatInput').addEventListener('input',pause);
    window.addEventListener('blur',pause);
    document.addEventListener('visibilitychange',pause);
    setInterval(async()=>{
        if(!canSpeak() || initiative || Date.now()-quietSince<40000) return;
        const p=profile(current);
        initiative=new AbortController();
        try{
            const response=await apiFetch('/api/personas/'+p.key+'/initiative',{method:'POST',signal:initiative.signal});
            const data=await response.json();
            if(!initiative.signal.aborted && p.key===current && canSpeak() && data.reply)appendChat('bot',data.reply);
        }catch(err){
            if(err.name!=='AbortError'&&p.key===current){
                $('Initiative').checked=false;
                showToast(err.message);
            }
        }finally{initiative=null;quietSince=Date.now();}
    },12000);
    async function refreshSpace(){
        const p=profile(current), rev=++sequence;
        $('Wake').disabled=true;
        try{
            const data=await request('/'+p.key+'/studio');
            if(rev!==sequence || current!==p.key)return;
            space=data;
            const chosen=profile(data.actor), running=data.enabled&&data.actor===p.key;
            $('Heartbeat').textContent=data.enabled?(chosen?.name||'其他人格')+' 正在独处':'自主心跳已关闭';
            $('Budget').textContent='今天共醒来 '+data.usage.wakes+' / '+data.max_wakes+' 次 · '
                +data.usage.tokens+' / '+data.max_tokens+' tokens';
            $('Wake').textContent=running?'停止独处':'让'+p.name+'独处';
            $('Wake').disabled=false;
            $('Works').replaceChildren();
            const show=(title,rows)=>{
                if(rows.length)$('Works').append(node('h3',title),...rows);
            };
            show('进行中的目标',data.goals.map(g=>node('p',g.title+(g.next_step?' · '+g.next_step:''))));
            show('最近的日记',data.diary.map(d=>node('p',d.text)));
            show('她的作品',data.works.map(w=>{
                const b=node('button',w.title+' · '+w.size+' 字');
                b.className='btn ghost sm';
                b.onclick=guard(async()=>{
                    const piece=await request('/'+p.key+'/studio?title='+encodeURIComponent(w.title));
                    if(current!==p.key||rev!==sequence)return;
                    $('Paper').hidden=false;
                    $('Paper').textContent=piece.title+'\n\n'+piece.body;
                });
                return b;
            }));
            $('Paper').hidden=true;
        }catch(err){if(current===p.key)$('Heartbeat').textContent=err.message;}
    }
    $('Studio').ontoggle=()=>{if($('Studio').open)refreshSpace();};
    $('Refresh').onclick=guard(refreshSpace);
    $('Wake').onclick=guard(async()=>{
        const enabled=!(space.enabled&&space.actor===current);
        if(enabled&&!confirm('为'+profile(current).name+'开启自主心跳和本地工作区？会使用配置的模型并可能计费，原来的独处人格会暂停。'))return;
        await request('/'+current+'/studio',{enabled,previous:space.actor});
        await refreshSpace();
    });
    $('Trial').onsubmit=guard(async()=>{
        const owner=current;
        $('Samples').hidden=true;
        const result=await request('/'+owner+'/experiment',{formula:$('Formula').value});
        if(current!==owner)return;
        $('Samples').textContent=result.samples.map((v,i)=>i+' → '+v).join('   ');
        $('Samples').hidden=false;
    });
    function renderMind(p,rows) {
        $('Mind').hidden=!p.custom;
        $('Thoughts').replaceChildren();
        if(!rows.length) $('Thoughts').append(node('p','有了自己的看法或想再聊的事，她可以从对话中摘下原话。这里目前是空的。'));
        for (const row of rows) {
            const card=node('article',''), top=node('div',''), del=node('button','忘记');
            top.className='person-actions';
            del.className='btn sm ghost';
            del.onclick=guard(async()=>{
                await request('/'+p.key+'/thoughts/'+row.id,{},'DELETE');
                if(current===p.key) await diary();
            });
            top.append(node('b',(row.kind==='open'?'想再聊 · ':'她的看法 · ')+row.topic), del);
            card.append(top,node('p',row.quote));
            if (row.previous) card.append(node('small','之前说过「'+row.previous+'」'));
            $('Thoughts').append(card);
        }
    }
    let reader=null, pollTimer, revision=0;
    function provider() {
        const cloud=$('Provider').value==='cloud';
        $('CloudRow').hidden=!cloud;
        $('Cloud').required=cloud;
        $('Cloud').checked=false;
        $('Vision').value=(cloud?reader?.cloud_model:reader?.local_model)||'';
        $('Service').textContent=cloud ? reader?.configured ?
            '每页最多一次模型请求，可能收费。请填写支持图片的模型名。' :
            '请在系统配置里填写多模态服务、视觉模型和密钥，或使用已配置的主模型服务。' :
            '仅连接本机 127.0.0.1:11434。请填入已安装的本地视觉模型名。';
        $('Recipient').textContent='仅本轮同意把所选页面、语气示例、偏好和上一页感想发给 '+(reader?.host||'未配置的服务');
        $('Begin').disabled=cloud&&!reader?.configured;
    }
    $('Provider').onchange=provider;
    $('Vision').oninput=$('Limit').oninput=()=>{ $('Cloud').checked=false; };
    async function renderReader(p) {
        clearTimeout(pollTimer);
        const rev=++revision;
        const show=p.private&&p.tools.includes('jm');
        $('JM').hidden=!show;
        const fresh=$('JM').dataset.owner!==p.key;
        if(fresh){
            $('JM').dataset.owner=p.key;
            $('JM').open=false;
            reader=null;
            $('Browse').reset();
            $('Browse').hidden=$('Stop').hidden=$('Forget').hidden=true;
            $('Notes').replaceChildren();
            $('Scores').replaceChildren();
            $('Progress').textContent='读取进度中…';
        }
        if(!show)return;
        try{
            const data=await request('/'+p.key+'/jm');
            if(current!==p.key || rev!==revision)return;
            const finished=reader?.active&&!data.active;
            const changed=reader?.host!==data.host||reader?.configured!==data.configured;
            reader=data;
            if(fresh||changed||finished) provider();
            $('Browse').hidden=data.active;
            $('Stop').hidden=!data.active;
            $('Forget').hidden=data.active||!data.pages;
            $('Progress').textContent=[data.status,data.reason,data.limit?'本轮 '+data.count+'/'+data.limit+' 页':'',
                '共 '+data.pages+' 页'].filter(Boolean).join(' · ');
            chips($('Scores'),Object.entries(data.scores).map(([k,v])=>k+' '+(v>0?'+':'')+v));
            $('Notes').replaceChildren(...data.notes.map(n=>{
                const card=node('article','');
                card.append(node('b',n.topic+' · JM'+n.book+' · '+n.page+'/'+n.total+' 页'),
                    node('p',n.observation),node('p','「'+n.opinion+'」'),
                    node('small',({like:'喜欢',neutral:'一般',dislike:'不喜欢'})[n.verdict]+' · '+
                        ({continue:'继续',switch:'换一本',stop:'休息'})[n.decision]));
                return card;
            }));
            if(data.active) pollTimer=setTimeout(()=>renderReader(p),1800);
            else if(finished && $('Dialog').open && !$('Diary').hidden) await diary();
        } catch(err){
            if(current===p.key && rev===revision)$('Progress').textContent=err.message;
        }
    }
    $('Browse').onsubmit=guard(async()=>{
        const p=profile(current), cloud=$('Provider').value==='cloud';
        const payload={model:$('Vision').value.trim(),limit:Number($('Limit').value),
            authorized:$('Authorize').checked,cloud,confirmation:cloud&&$('Cloud').checked?reader.host:''};
        $('Authorize').checked=$('Cloud').checked=false;
        await request('/'+p.key+'/jm',payload);
        if(current===p.key)await renderReader(p);
    });
    $('Stop').onclick=guard(async()=>{
        await request('/'+current+'/jm',{},'DELETE');
        await diary();
    });
    $('Forget').onclick=guard(async()=>{
        if(!confirm('清除这个人格的自主阅读笔记、进度、偏好及对应日记？手工记录和聊天历史会保留。'))return;
        await request('/'+current+'/jm?forget=true',{},'DELETE');
        await diary();
    });
    $('Dialog').addEventListener('close',()=>{
        clearTimeout(pollTimer);
        revision++;
        $('Authorize').checked=$('Cloud').checked=false;
    });
    $('Private').onchange=()=>{
        $('Stage').hidden=$('Stage').disabled=$('Private').checked;
        const jm=$('Options').querySelector('input[value="jm"]');
        jm.disabled=jm.parentElement.hidden=!$('Private').checked;
    };
    $('Select').onchange=()=>switchTo($('Select').value);
    $('Close').onclick=()=>$('Dialog').close();
    $('New').onclick=guard(async()=>{if(!catalog) await reload();editor('');});
    $('Change').onclick=()=>editor(current);
    $('Manage').onclick=guard(async()=>{if(!catalog) await reload();await diary();open(false);});
    $('More').onclick=guard(()=>diary(true));
    $('Edit').onsubmit=guard(async()=>{
        const data={key:editing,name:$('Label').value.trim(),style:$('Prompt').value.trim(),
            tools:new FormData($('Edit')).getAll('tool'),private:$('Private').checked,speech:$('Speech').value};
        const result=await request('',data);
        await reload(result.key);
        await diary();
        open(false);
        $('Feedback').textContent='已保存，当前对话已切换到这个人格。';
    });
    $('Add').onsubmit=guard(async()=>{
        await request('/'+current+'/diary',{kind:$('Kind').value,amount:Number($('Amount').value)});
        await diary();
        $('Feedback').textContent='已记入本人名下，对话从下一次回复起使用新的成长值。';
    });
    $('Read').onsubmit=guard(async()=>{
        const owner=current;
        $('Reaction').textContent='正在共读…';
        try {
            const result=await request('/'+owner+'/read',{kind:$('BookType').value,text:$('Passage').value.trim()});
            if (owner!==current) return;
            $('Passage').value='';
            $('Reaction').textContent=result.reply;
            await diary();
        } catch (err) {
            if (owner===current) $('Reaction').textContent=err.message;
        }
    });
    reload().catch(e=>showToast(e.message));
    return {profile, active:()=>current, lock:locked=>{
        pause();
        for (const id of ['Select','New','Manage']) $(id).disabled=locked;
    }};
})();

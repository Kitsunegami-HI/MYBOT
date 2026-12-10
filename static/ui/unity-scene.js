/* Same-origin Unity frame: receives display state only; never creates tasks. */
(()=>{
    let instance,ready=false,failed=false;
    const pending=new Map(),canvas=document.getElementById('scene'),message=document.getElementById('message');
    const notify=(state,text)=>{
        message.textContent=text;
        parent.postMessage({type:'mybot-viewer',state,message:text,engine:'unity'},location.origin);
    };
    function fail(){if(failed)return;failed=true;document.getElementById('notice').hidden=false;notify('error','场景载入失败，可重试或切换简洁场景。');}
    function send(data){if(instance&&ready)instance.SendMessage('MyBotBridge','ReceiveCommand',JSON.stringify(data));else pending.set(data.command,data);}
    window.mybotSceneState=(state,text)=>{
        if(state==='ready'){
            ready=true;document.getElementById('notice').hidden=true;
            if(instance){for(const value of pending.values())send(value);pending.clear();}
        }
        if(state==='error'){fail();return;}
        notify(state,text);
    };
    window.addEventListener('message',event=>{
        if(event.origin!==location.origin||event.source!==parent||event.data?.type!=='mybot-viewer-command')return;
        const data=event.data;
        if(!['work-state','preview-action','view','pause','reduced-motion'].includes(data.command))return;
        const command={command:data.command,enabled:!!data.enabled,view:data.view==='close'?'close':'wide'};
        if(data.command==='work-state'){
            const state=data.state||{};
            command.configured=!!state.configured;
            command.state={id:String(state.id||''),status:state.status||'idle',goal:String(state.goal||'等待你的下一个目标').slice(0,6000),phase:String(state.phase||''),
                plan:Array.isArray(state.plan)?state.plan.slice(0,20).map(value=>String(value).slice(0,1000)):[],tool_calls:Number.isFinite(state.tools)?Math.max(0,state.tools):0,
                events:Array.isArray(state.events)?state.events.slice(-8).map(event=>({kind:String(event.kind||''),tool:String(event.tool||'').slice(0,100),ok:event.ok===true,
                    text:['tool_result','check'].includes(event.kind)?'':String(event.text||'').slice(0,300)})):[],
                verification:state.verification?{passed:state.verification.passed===true,summary:String(state.verification.summary||'').slice(0,600)}:null,error:String(state.error||'').slice(0,600)};
        }
        send(command);
    });
    canvas.addEventListener('webglcontextlost',event=>{event.preventDefault();fail();});
    window.addEventListener('error',fail);
    window.addEventListener('pagehide',()=>{instance?.Quit().catch(()=>{});});
    async function start(){
        try{
            if(!document.createElement('canvas').getContext('webgl2'))throw new Error('WebGL 2 unavailable');
            // Unity creates its own context after this capability check.
            const response=await fetch('/api/work/scene',{cache:'no-store'});
            if(!response.ok)throw new Error('Scene metadata unavailable');
            const build=await response.json();if(!build.ready)throw new Error('Build unavailable');
            await new Promise((resolve,reject)=>{const script=document.createElement('script');script.src=build.files.loader;script.onload=resolve;script.onerror=reject;document.head.append(script);});
            instance=await createUnityInstance(canvas,{
                dataUrl:build.files.data,frameworkUrl:build.files.framework,codeUrl:build.files.code,
                companyName:'MyBot',productName:'MyBot WorkScene',productVersion:build.version,
                devicePixelRatio:Math.min(devicePixelRatio||1,1.5),showBanner:(text,type)=>{if(type==='error')fail();},
                cacheControl:()=> 'must-revalidate'
            },progress=>{
                document.getElementById('progress').value=progress;
                notify('loading',progress<1?`正在载入工作场景 ${Math.round(progress*100)}%`:'正在载入人物…');
            });
            if(ready){for(const value of pending.values())send(value);pending.clear();}
            send({command:'reduced-motion',enabled:matchMedia('(prefers-reduced-motion: reduce)').matches});
        }catch(error){console.error('MyBot Unity scene:',error);fail();}
    }
    start();
})();

window.liveStudio = (() => {
    const $ = id => document.getElementById('air' + id);
    const byId = id => document.getElementById(id);
    const stateNames = {pending:'回复中',answered:'已回复',failed:'回复失败',skipped:'略过',busy:'忙时略过',filtered:'已过滤',
        queued:'排队中',expired:'已过时',paused:'已暂停',cancelled:'已取消',wait:'暂不接话',ignored:'略过',voted:'已投票'};
    const obsUrl = new URL('/vrm?studio=1', location.origin).href;
    const pressed = (el, on) => el.setAttribute('aria-pressed', String(on));
    const offline = () => !status || status.status === 'offline';
    const pad = n => String(n).padStart(2,'0');
    const fmt = n => n == null ? '—' : n.toLocaleString('zh-CN');
    let control = 'auto', mode = 'rehearsal', host = 'sister', status, active = false;
    let busy = false, polling = false, request = 0, failed = false;
    let filter = 'all', follow = true, feedKey, pin, lastHost = 0, syncedAt = 0;
    let lastMedia = 'idle', mediaRevision = 1, reportedAt = 0, retryMedia = false;
    const focusLabels = {camera:'镜头',partner:'搭档',chat:'弹幕',music:'音乐',screen:'画面'};
    const moodLabels = {relaxed:'松弛',warm:'愉快',bright:'兴奋',shy:'害羞',curious:'好奇',gentle:'关切'};
    function drawPresence(data) {
        $('Presence').hidden = !data;
        if (!data) return;
        $('Focus').textContent = focusLabels[data.focus] || '镜头';
        $('Mood').textContent = moodLabels[data.mood] || '松弛';
        $('Presence').dataset.mood = data.mood;
        const energy = Math.round(data.energy * 100);
        $('Energy').style.setProperty('--energy', energy + '%');
        $('Energy').setAttribute('aria-valuenow', energy);
        liveMedia.command('live_presence', {type:'live_presence', ...data});
    }
    async function reportMedia() {
        if (offline()) return;
        const media = active ? liveMedia.signal() : 'idle';
        const changed = media !== lastMedia;
        const now = performance.now();
        if (!changed && (retryMedia ? now - reportedAt < 1500 : media === 'idle' || now - reportedAt < 8000)) return;
        const session = status.session;
        const revision = mediaRevision = Math.max(mediaRevision, status.media_revision) + 1;
        lastMedia = media;
        reportedAt = now;
        retryMedia = false;
        try {
            await apiFetch('/api/live/media', {method:'POST',keepalive:true,
                headers:{'Content-Type':'application/json'},body:JSON.stringify({session,revision,media})});
            if (changed && session === status.session && revision === mediaRevision) refresh();
        } catch {
            if (session !== status.session || revision !== mediaRevision) return;
            retryMedia = true;
            if (changed) showToast('播放状态同步失败，正在重试');
        }
    }
    function drawTime() {
        const extra = !offline() && !failed ? (performance.now() - syncedAt)/1000 : 0;
        const t = Math.floor((status?.duration || 0) + extra);
        $('Timer').textContent = [Math.floor(t/3600), Math.floor(t/60)%60, t%60].map(pad).join(':');
    }
    function drawRuntime(running) {
        const r = status?.runtime;
        $('Runtime').hidden = !r || !(running || status.history.length || r.used);
        if (!r) return '';
        const paused = r.cooldown > 0 || r.used >= r.limit;
        const c = r.calls, o = r.outcomes;
        $('Runtime').dataset.paused = String(paused);
        $('RunName').textContent = running ? '本场' : '上场';
        $('Usage').textContent = status.use_ai ? 'AI ' + r.used + ' / ' + r.limit + ' 次' : 'AI 未启用';
        $('Backlog').textContent = running && status.use_ai ? '排队 ' + r.queued + ' / ' + r.capacity :
            '已回复 ' + status.reply_count + ' 条';
        $('Breakdown').textContent = '调用次数  ·  主持 ' + (c.host||0) + '  /  准备 ' + (c.prepare||0) + '  /  筛选 ' + (c.filter||0) + '  /  回复 ' + (c.reply||0);
        $('Outcomes').textContent = '忙时略过 ' + (o.busy||0) + '  ·  过时 ' + (o.expired||0) + '  ·  取消 ' + (o.cancelled||0) + '  ·  失败 ' + (o.failed||0);
        if (!running || !status.use_ai || !paused) return '';
        if (r.used >= r.limit) return status.host_pending ? '正在处理本场最后一次 AI 调用' : '已达本场上限 · 暂停 AI，继续接收弹幕';
        return '连续接话失败 · ' + r.cooldown + ' 秒后允许重试';
    }
    function syncPersona() {
        if (!offline()) $('Person').value=status.persona;
        const p=window.personStudio?.profile($('Person').value);
        $('Sis').closest('.air-personas').hidden=!!p && p.key!=='default';
        $('Abilities').textContent=['交流','倾听',...(p?.live||[])].join(' · ');
    }
    function drawProgram(running,locked,pause) {
        const p=status?.program, local=mode==='rehearsal';
        $('Person').disabled=locked;
        syncPersona();
        $('Program').hidden=!running || !p || (!local && !status.use_ai);
        if ($('Program').hidden) return;
        const hold=control!=='auto'?'等待交还主持权':status.media.endsWith('_playing')?'播放中 · 安静陪伴':
            !local&&status.connection!=='connected'?'等待连接':pause?'AI 已暂停':'';
        const preparing={main:'安排下一段',prompt:'子 AI 正在出题',poll:'子 AI 正在准备投票'};
        const labels={talk:'闲聊',rest:'倾听',poll:'投票',prompt:'互动',story:'故事'};
        $('Kind').textContent=hold?'暂停':p.preparing?'准备':labels[p.kind]||'导演';
        $('Segment').textContent=preparing[p.preparing]||p.title||'等待下一段';
        $('Countdown').textContent=hold||p.preparing||!p.title?'':p.remaining+' 秒';
        $('Advance').disabled=!!(locked||hold||status.host_pending||status.runtime.queued);
        $('Progress').value=p.duration ? 100*(1-p.remaining/p.duration) : 0;
        const source={local:'本地彩排',main:'主 AI 主持',sub:'主 AI 主持 · 子 AI 出题',fallback:'助手不可用 · 转为闲聊'};
        $('PlanNote').textContent=hold|| (p.preparing?'正在准备内容…':
            [p.previous_result?'上轮 '+p.previous_result:'',source[p.source],
             p.options.length?(local?'点选投票 · 同名可改票':'弹幕发 A 或 B 投票'):''].filter(Boolean).join('  /  '));
        $('Ballot').hidden=!p.options.length||!!p.preparing;
        p.options.forEach((label,i)=>{
            const id=i?'B':'A', b=$('Vote'+id);
            b.disabled=!!(locked||hold||!local||!p.remaining);
            b.textContent=id+'  '+label+' · '+p.votes[i]+' 票';
        });
    }
    function controls() {
        const running = !offline(), local = mode === 'rehearsal';
        const locked = busy || !status || failed;
        const connecting = {connecting:'正在连接', connected:'弹幕已连接',retrying:'断线重连中'};
        $('State').textContent = failed ? '服务不可用' : !running ? '待机' : local ? '彩排中' : connecting[status.connection] || '未连接';
        $('Screen').dataset.on = String(running && !failed);
        $('Source').textContent = local ? '本地彩排' : running ? '房间 ' + status.room_id : 'B 站';
        $('Go').textContent = running ? local ? '结束彩排' : '断开连接' : local ? '开始彩排' : '连接弹幕';
        $('Go').classList.toggle('stopping', running);
        $('Go').disabled = locked;
        $('Local').disabled = $('Room').disabled = running || locked;
        pressed($('Local'), local); pressed($('Room'), !local);
        pressed($('Sis'), host === 'sis'); pressed($('Sister'), host === 'sister');
        $('Sis').disabled = $('Sister').disabled = locked;
        $('Consent').hidden = local || running;
        const ai = running ? status.use_ai : $('AI').checked;
        $('AI').disabled = locked || running;
        $('Auto').disabled = !ai;
        $('Footnote').textContent = ai ? '使用已配置的模型 · 不在 B 站发言' : '本地规则彩排 · 不调用模型，不发到 B 站';
        const manual = control === 'manual', together = control === 'together';
        document.querySelectorAll('[data-control]').forEach(b => {
            pressed(b,b.dataset.control===control);
            b.disabled = locked;
        });
        const pause = drawRuntime(running);
        drawProgram(running,locked,pause);
        $('Direction').textContent = manual ? '由你主持 · 她会听，不会自动接话' :
            pause || (running && status.host_error) || (
            !local && !ai ? '只接收弹幕 · AI 发言已关闭' :
            running && status.media?.endsWith('_playing') ? '播放中 · 暂停暖场和播报，仍可文字互动' :
            together ? '你先说，她来接话 · 暂停主动暖场' :
            running && status.host_pending ? '正在组织下一句话…' :
            running && status.host_waiting ? '她想先听一会儿 · 有新弹幕仍会接话' :
            '她会自己回应观众，安静时主动找话题');
        $('Partner').hidden = control === 'auto';
        $('PartnerText').placeholder = manual ? '记下你说的话，不发到公屏…' : '说一句，让她接话…';
        $('Partner').querySelector('button').disabled = locked || (!running && !local);
        $('Compose').hidden = !local;
        $('RemoteTip').hidden = local;
        $('RemoteTip').textContent = !running ? '连接后接收真实弹幕。默认只读，视频推流请使用 OBS。' :
            manual || pause ? '暂停自动发言 · 只接收弹幕' :
            status.auto_reply ? 'AI 将自动筛选并公开回复。断开连接后停止。' : ai ? 'AI 主持中 · 不发送公开弹幕' : '只读模式 · 不会向 B 站发布消息';
        $('Hint').textContent = failed ? '正在重试' : !local && status?.connection === 'retrying' ? '连接失败，请检查房间号与 Cookie' :
            ai ? '仅文字进入模型，素材留在本机' : '场内可随时更新';
        $('VoiceLabel').hidden = !ai;
        $('Voice').disabled = locked;
        $('Topic').disabled = locked;
        $('Apply').hidden = !running || (status.topic === $('Topic').value.trim() && status.speak === $('Voice').checked);
        $('Apply').disabled = locked;
        $('Compose').querySelectorAll('button,input').forEach(b => b.disabled = locked || !local);
        drawTime();
    }
    function showPin(item) {
        pin = item;
        $('Pin').hidden = !pin;
        $('Pin').textContent = pin ? pin.name + '  /  ' + pin.content : '';
        $('Feed').querySelectorAll('[data-pin]').forEach(b => {
            const on = Number(b.dataset.pin) === pin?.id;
            pressed(b, on);
            b.textContent = on ? '取消置顶' : '置顶';
        });
    }
    $('Pin').onclick = () => showPin(null);
    // Expanding the summary or rotating a phone also changes how much chat fits.
    new ResizeObserver(() => {
        if (follow && active) $('Feed').scrollTop = $('Feed').scrollHeight;
    }).observe($('Feed'));
    function node(tag, text, cls) {
        const el = document.createElement(tag);
        el.textContent = text;
        if (cls) el.className = cls;
        return el;
    }
    function redraw() {
        const feed = $('Feed'), list = status?.history || [];
        const key = JSON.stringify([filter, list, mode, offline(), failed]);
        if (feedKey === key) return;
        feedKey = key;
        const items = list.filter(h => filter === 'all' || h.role === filter);
        const at = feed.scrollTop, buffer = document.createDocumentFragment();
        if (!items.length) {
            const empty = node('div','','air-empty');
            empty.append(node('i',''),node('strong',failed ? '暂时无法读取弹幕' : filter !== 'all' ? '还没有这类消息' : '等待第一条弹幕'));
            empty.append(node('span', failed ? '将自动重试' : mode === 'rehearsal' ? '点击下方示例，或输入弹幕试试' : '连接后，互动记录会显示在这里'));
            buffer.append(empty);
        }
        for (const h of items) {
            const row = node('div','','air-message ' + h.role);
            const name = h.name || h.user_name || '观众';
            const meta = node('div','','air-byline');
            meta.append(node('b', name), node('time', h.time.slice(11,19)));
            if (h.state) meta.append(node('small', stateNames[h.state] || '',h.state));
            if (h.role === 'viewer') {
                const button = node('button','置顶');
                button.dataset.pin = h.id;
                button.title = '置顶至本机预览，OBS 透明人物源不含弹幕';
                button.onclick = () => showPin(pin?.id === h.id ? null : h);
                meta.append(button);
            }
            const body = node('div','');
            body.append(meta,node('p',h.content));
            row.append(node('span',h.role === 'host' ? '主' : h.role === 'system' ? '↻' : Array.from(name)[0]),body);
            buffer.append(row);
        }
        feed.replaceChildren(buffer);
        showPin(pin);
        feed.scrollTop = follow ? feed.scrollHeight : at;
    }
    function sync(next) {
        const running = next.status !== 'offline';
        const previous = status;
        status = next;
        syncedAt = performance.now();
        failed = false;
        if (running) {
            if (previous?.session !== next.session) {
                mediaRevision = next.media_revision;
                retryMedia = false;
                lastMedia = 'idle';
                if (previous?.session) liveMedia.clear();
            }
            $('AI').checked = next.use_ai;
            control = next.control;
            mode = next.mode;
            host = next.status;
            if (!previous || previous.status === 'offline' || previous.topic !== next.topic || previous.speak !== next.speak) {
                $('Topic').value = next.topic;
                $('Voice').checked = next.speak;
                showPin(null);
            }
        } else if (previous && previous.status !== 'offline') {
            $('AI').checked = $('Auto').checked = $('Voice').checked = false;
            liveMedia.clear();
            showPin(null);
        }
        $('Total').textContent = fmt(next.chat_count);
        $('Replies').textContent = fmt(next.reply_count);
        $('Heat').textContent = fmt(next.popularity);
        $('Likes').textContent = fmt(next.likes);
        drawPresence(next.presence);
        if (running) reportMedia();
        if (next.cue && next.cue.id !== lastHost) {
            liveMedia.command('live_cue', next.cue);
            lastHost = next.cue.id;
        }
        controls();
        redraw();
    }
    async function refresh() {
        if (!active || polling || busy || document.hidden) return;
        const seq = ++request;
        polling = true;
        try {
            const data = await (await apiFetch('/api/live/status')).json();
            if (seq === request) sync(data);
        } catch (e) {
            if (seq === request) {
                if (!failed) showToast(e.message);
                failed = true;
                controls(); redraw();
            }
        } finally { polling = false; }
    }
    async function post(action, data={}) {
        if (busy) return false;
        ++request;
        busy = true;
        controls();
        try {
            const r = await apiFetch('/api/live/'+action,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
            const result = await r.json();
            sync(result.live);
            return true;
        } catch (e) {
            showToast(e.message);
            return false;
        } finally {
            busy = false;
            controls();
        }
    }
    async function start() {
        const use_ai = $('AI').checked;
        const auto_reply = use_ai && mode === 'bilibili' && $('Auto').checked;
        if (use_ai && !confirm('主 AI 会安排环节和发言，子 AI 可筛选弹幕、准备互动，共用本场额度，可能产生费用。'+
            (auto_reply?'将使用当前 B 站账号公开回复弹幕。':'不会向 B 站公开发弹幕。')+'是否开启？')) return false;
        const ok = await post('start', {mode, host, control, use_ai, persona:$('Person').value, media:liveMedia.signal(),
            speak:use_ai && $('Voice').checked, topic:$('Topic').value.trim(), auto_reply});
        if (ok) setFilter('all');
        return ok;
    }
    document.querySelectorAll('[data-control]').forEach(b => b.onclick = () => {
        if (offline()) { control=b.dataset.control; controls(); }
        else post('control',{control:b.dataset.control});
    });
    $('Partner').onsubmit = async e => {
        e.preventDefault();
        const text = $('PartnerText').value.trim();
        if (!text || (offline() && (mode !== 'rehearsal' || !await start()))) return;
        if (await post('join',{text})) { $('PartnerText').value=''; setFilter('all'); }
    };
    $('Go').onclick = () => offline() ? start() : post('stop');
    $('Person').onchange = () => offline() ? syncPersona() :
        post('persona',{session:status.session,persona:$('Person').value});
    $('Advance').onclick = () => post('advance',{session:status.session,number:status.program.number});
    for (const vote of ['A','B']) $('Vote'+vote).onclick=()=>send(vote);
    $('Local').onclick = () => { mode='rehearsal'; $('Auto').checked=false; controls(); redraw(); };
    $('Room').onclick = () => { mode='bilibili'; controls(); redraw(); };
    for (const id of ['Sister','Sis']) $(id).onclick = () => {
        const next = id.toLowerCase();
        if (next === host) return;
        if (offline()) { host = next; controls(); } else post('switch_'+next);
    };
    $('AI').onchange = () => { $('Auto').checked = $('Voice').checked = false; controls(); };
    $('Voice').onchange = controls;
    $('Topic').oninput = controls;
    $('Topic').onkeydown = e => { if (e.key === 'Enter' && !e.isComposing && !offline()) $('Apply').click(); };
    $('Apply').onclick = () => post('activity',{speak:$('Voice').checked,topic:$('Topic').value.trim()});
    function setFilter(next) {
        filter = next;
        document.querySelectorAll('[data-air-role]').forEach(b => pressed(b,b.dataset.airRole === next));
        redraw();
    }
    document.querySelectorAll('[data-air-role]').forEach(b => b.onclick = () => setFilter(b.dataset.airRole));
    $('Follow').onclick = () => {
        follow = !follow; pressed($('Follow'),follow);
        if (follow) $('Feed').scrollTop = $('Feed').scrollHeight;
    };
    async function send(text) {
        if (!text.trim() || mode !== 'rehearsal' || busy) return false;
        if (offline() && !await start()) return false;
        const ok = await post('rehearse',{text:text.trim(),name:$('Nick').value.trim()});
        if (ok) setFilter('all');
        return ok;
    }
    $('Form').onsubmit = async e => {
        e.preventDefault();
        if (await send($('Text').value)) $('Text').value = '';
        $('Text').focus();
    };
    document.querySelectorAll('[data-air-text]').forEach(b => b.onclick = () => send(b.dataset.airText));
    $('ObsUrl').value = obsUrl;
    $('Screen').querySelector('a').href = obsUrl;
    $('Obs').onclick = async () => {
        try { await navigator.clipboard.writeText(obsUrl); showToast('已复制 OBS 透明人物源地址'); }
        catch { prompt('请复制 OBS 透明人物源地址', obsUrl); }
    };
    $('Settings').onclick = async () => {
        const cfg = await (await apiFetch('/api/config')).json();
        const r = cfg.bilibili_live || {}, l = cfg.live || {};
        $('Enabled').checked = Boolean(l.enabled);
        $('MaxCalls').value = Number.isInteger(l.max_ai_calls) && l.max_ai_calls >= 1 && l.max_ai_calls <= 3000 ? l.max_ai_calls : 60;
        $('Alt').value = l.sister_name || '小莓';
        $('Limit').value = Math.max(1,Math.min(25,Number(l.reply_max_length) || 25));
        $('Persona').value = l.sister_persona || '';
        byId('bili_room_id').value = r.room_id || '';
        byId('bili_uid').value = r.uid || '';
        byId('bili_cookie').placeholder = r.cookie ? '已保存，留空不修改' : '请输入本人的登录凭据';
        byId('bili_admin_users_live').value = (r.admin_users || []).join(',');
        byId('bili_blacklist_users_live').value = (r.blacklist_users || []).join(',');
        byId('live_rtmp_url').value = l.rtmp_url || '';
        byId('live_ffmpeg_path').value = l.ffmpeg_path || 'ffmpeg';
        byId('live_rtmp_key').placeholder = l.rtmp_key ? '已保存，留空不修改' : '未配置';
        $('ConfigInfo').textContent = '连接设置在下一场生效';
        $('Dialog').showModal();
    };
    $('Close').onclick = () => $('Dialog').close();
    $('Dialog').onclose = () => { byId('bili_cookie').value = byId('live_rtmp_key').value = ''; };
    $('Options').onsubmit = async e => {
        e.preventDefault();
        const field = id => byId(id).value.trim();
        const ids = id => field(id).split(/[,，\s]+/).filter(Boolean);
        const room = {room_id:field('bili_room_id'), uid:field('bili_uid'),
            admin_users:ids('bili_admin_users_live'), blacklist_users:ids('bili_blacklist_users_live')};
        const live = {enabled:$('Enabled').checked,sister_name:$('Alt').value.trim(),sister_persona:$('Persona').value,
            max_ai_calls:Number($('MaxCalls').value),reply_max_length:Number($('Limit').value)||25,rtmp_url:field('live_rtmp_url'),ffmpeg_path:field('live_ffmpeg_path')||'ffmpeg'};
        if (field('bili_cookie')) room.cookie=field('bili_cookie');
        if (field('live_rtmp_key')) live.rtmp_key=field('live_rtmp_key');
        $('Save').disabled=true;
        try {
            await apiFetch('/api/config', {method:'POST',headers:{'Content-Type':'application/json'},
                body:JSON.stringify({bilibili_live:room,live})});
            for (const key of ['sister_name','sister_persona','reply_max_length']) byId(key).value = live[key];
            for (const key of ['admin_users','blacklist_users']) byId('bili_'+key).value = room[key].join(',');
            byId('live_enabled').checked = live.enabled;
            toggleLiveConfig();
            $('Dialog').close();
            showToast('设置已保存，重新连接时使用新的房间配置');
        } catch (err) { $('ConfigInfo').textContent = err.message; }
        finally { $('Save').disabled=false; }
    };
    window.addEventListener('message', e => {
        if (e.origin !== location.origin || e.source !== $('Frame').contentWindow || e.data?.type !== 'mybot-viewer') return;
        if (e.data.state === 'vmc') return;
        $('Load').textContent = e.data.message;
        $('Load').hidden = e.data.state === 'ready';
        if (e.data.state === 'ready') {
            liveMedia.command('pause', !active);
            if (!offline()) liveMedia.command('live_cue',status.cue);
            drawPresence(status?.presence);
        }
    });
    function activate(on) {
        active = on;
        if (active) {
            if (!$('Topic').value) $('Topic').value = byId('live_topic').value;
            const model = activeModelPath || '/static/vrm/Chocolat.vrm';
            if ($('Frame').dataset.model !== model) {
                $('Frame').dataset.model = model;
                $('Frame').src = '/static/ui/vrm-embed.html?embed=1&live=1&model=' + encodeURIComponent(model);
                $('Name').textContent = byId('avatarName').textContent;
            }
            controls();
            refresh();
        } else {
            liveMedia.leave();
            reportMedia();
        }
        liveMedia.command('pause', !active);
    }
    setInterval(() => {
        if (active && !document.hidden) { drawTime(); refresh(); }
        if (active || retryMedia) reportMedia();
    }, 1200);
    document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
    if (currentTab === 'live') activate(true);
    return {activate, reportMedia, syncPersona};
})();

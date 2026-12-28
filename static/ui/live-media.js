// Local media never enters the chat API. Release every capture track when leaving the source.
window.liveMedia = (() => {
    const $ = id => document.getElementById('air' + id);
    const screen = $('Screen'), video = $('Video'), audio = $('Audio');
    let source = 'avatar', files = [], index = 0, url, stream, lyrics = [], generation = 0;
    let audioCtx, analyser, samples, tick;
    const player = () => source === 'audio' ? audio : video;
    const pad = n => String(n).padStart(2, '0');
    const clock = n => Math.floor(n / 60) + ':' + pad(Math.floor(n % 60));
    const command = (command, enabled) => $('Frame').contentWindow?.postMessage(
        { type:'mybot-viewer-command', command, enabled }, location.origin);

    // The only part of local playback exposed to the host is this fixed state.
    function signal() {
        if (stream) return 'window';
        if (!url || player().error) return 'idle';
        const el = player();
        return source + (el.ended ? '_ended' : el.paused ? '_paused' : '_playing');
    }

    function followAudio() {
        clearInterval(tick);
        command('mouth', 0);
        command('accent', null);
        if (source !== 'audio' || audio.paused || !audio.src || !window.AudioContext) return;
        if (!audioCtx) {
            audioCtx = new AudioContext();
            analyser = audioCtx.createAnalyser();
            analyser.fftSize = 2048;
            samples = new Uint8Array(analyser.fftSize);
            audioCtx.createMediaElementSource(audio).connect(analyser).connect(audioCtx.destination);
        }
        audioCtx.resume();
        // Keep the envelope and transients inside this browser. No microphone or network.
        let baseline = 0, accent = 0;
        tick = setInterval(() => {
            analyser.getByteTimeDomainData(samples);
            let power = 0;
            for (const value of samples) power += ((value - 128) / 128) ** 2;
            const rms = Math.sqrt(power / samples.length);
            const attack = Math.max(0, rms - 1.12*baseline - .008);
            baseline += (rms-baseline)*.15;
            accent = Math.min(1, Math.max(accent*.72, attack/(.055+baseline)));
            command('accent', accent);
            if ($('Lip').checked) command('mouth', Math.min(.86, rms*3.8));
        }, 50);
    }
    function render() {
        const isAudio = source === 'audio';
        const el = player(), ready = Boolean(url);
        $('Media').hidden = source === 'avatar';
        $('Words').hidden = $('LipChoice').hidden = !isAudio;
        $('Pick').textContent = isAudio ? '选择音轨' : source === 'video' ? '选择视频' : stream ? '停止共享' : '选择窗口';
        $('Track').textContent = files[index]?.name || (stream ? '仅本机预览' : source === 'window' ? '仅共享所选窗口' : '支持多选 · 文件留在本机');
        $('Track').title = $('Track').textContent;
        $('Words').textContent = lyrics.length ? '歌词已载入' : '导入 LRC';
        $('Words').disabled = !ready;
        $('Player').hidden = !ready;
        $('Play').textContent = el.paused ? '播放' : '暂停';
        $('Next').hidden = files.length < 2;
        $('Next').textContent = isAudio ? '下一首' : '下一条';
        video.hidden = !(stream || (source === 'video' && ready));
        screen.classList.toggle('has-picture', !video.hidden);
        command('watch', !video.hidden);
        screen.classList.toggle('has-music', isAudio && ready);
        updatePosition();
        window.liveStudio?.reportMedia();
    }
    function updatePosition() {
        const el = player(), now = el.currentTime || 0;
        const duration = Number.isFinite(el.duration) ? el.duration : 0;
        $('Position').textContent = clock(now) + ' / ' + clock(duration);
        $('Seek').value = duration ? Math.round(now * 1000 / duration) : 0;
        const line = source === 'audio' && !el.ended && lyrics.find(l => l.time <= now);
        $('Lyric').textContent = line?.text || '';
        $('Lyric').hidden = !line?.text;
    }
    function release() {
        ++generation;
        stream?.getTracks().forEach(track => track.stop());
        stream = null;
        video.srcObject = null;
        for (const el of [audio, video]) {
            el.pause();
            if (el.hasAttribute('src')) { el.removeAttribute('src'); el.load(); }
        }
        if (url) URL.revokeObjectURL(url);
        url = null;
        lyrics = [];
        followAudio();
    }
    function clear() {
        release();
        files = [];
        index = 0;
        render();
    }
    function select(next) {
        release();
        index = next;
        url = URL.createObjectURL(files[index]);
        player().src = url;
        render();
    }
    async function capture() {
        if (stream) { clear(); return; }
        if (!navigator.mediaDevices?.getDisplayMedia) return showToast('此浏览器不支持窗口共享，请使用本机 Chrome 或 Edge');
        const version = ++generation;
        try {
            const result = await navigator.mediaDevices.getDisplayMedia({video:{displaySurface:'window'}, audio:false});
            if (version !== generation || currentTab !== 'live') {
                result.getTracks().forEach(track => track.stop());
                return;
            }
            stream = result;
            stream.getVideoTracks()[0].addEventListener('ended', () => { if (result === stream) clear(); });
            video.srcObject = stream;
            await video.play();
            render();
        } catch (error) {
            if (version === generation) {
                clear();
                showToast(error.name === 'NotAllowedError' ? '未共享窗口' : '无法预览该窗口，请重新选择');
            }
        }
    }
    $('Pick').onclick = () => {
        if (source === 'window') return capture();
        $('File').accept = source === 'audio' ? 'audio/*' : 'video/*';
        $('File').click();
    };
    $('File').onchange = event => {
        const chosen = Array.from(event.target.files);
        event.target.value = '';
        if (!chosen.length || !['video','audio'].includes(source)) return;
        files = chosen;
        select(0);
    };
    $('Words').onclick = () => $('Lrc').click();
    $('Lrc').onchange = async event => {
        const file = event.target.files[0], version = generation;
        event.target.value = '';
        if (!file) return;
        if (file.size > 512 * 1024) return showToast('歌词文件过大，请选择 512 KB 以内的 LRC');
        const raw = await file.text();
        if (version !== generation) return;
        const entries = [];
        for (const line of raw.split(/\r?\n/)) {
            const tags = line.matchAll(/\[(\d+):(\d{1,2}(?:\.\d+)?)\]/g);
            const text = line.slice(line.lastIndexOf(']') + 1).trim();
            for (const tag of tags) entries.push({ time:Number(tag[1])*60 + Number(tag[2]), text });
        }
        if (!entries.length) return showToast('没有找到 LRC 时间标记');
        lyrics = entries.sort((a,b) => b.time - a.time);
        render();
    };
    $('Next').onclick = () => select((index + 1) % files.length);
    $('Play').onclick = () => player().paused ? player().play().catch(() => showToast('播放失败，请检查媒体格式')) : player().pause();
    $('Seek').oninput = e => {
        if (Number.isFinite(player().duration)) player().currentTime = player().duration * Number(e.target.value) / 1000;
    };
    $('Lip').onchange = () => { if (!$('Lip').checked) command('mouth', 0); };
    $('Unload').onclick = clear;
    for (const el of [audio, video]) {
        el.ontimeupdate = () => {
            updatePosition();
            if (!el.paused) window.liveStudio?.reportMedia();
        };
        el.onloadedmetadata = render;
        el.onplay = el.onpause = el.onended = () => {
            render();
            if (el === audio) followAudio();
        };
        el.onerror = () => {
            if (el.hasAttribute('src')) {
                render();
                showToast('浏览器无法解码这个文件，请换一种格式');
            }
        };
    }
    $('Full').onclick = () => document.fullscreenElement ? document.exitFullscreen() : screen.requestFullscreen();
    $('Reset').onclick = () => command('reset', true);
    window.addEventListener('pagehide', clear);
    document.querySelectorAll('[data-air-source]').forEach(b => b.onclick = () => {
        if (source !== b.dataset.airSource && (url || stream) && !confirm('切换来源将移除当前本地素材或停止窗口共享，继续吗？')) return;
        liveMedia.setSource(b.dataset.airSource);
    });
    return {
        command, clear, signal,
        leave() { if (source === 'window') clear(); else player().pause(); },
        setSource(next) {
            if (source === next) return;
            clear();
            source = next;
            screen.dataset.source = source;
            document.querySelectorAll('[data-air-source]').forEach(b =>
                b.setAttribute('aria-pressed', String(b.dataset.airSource === source)));
            render();
        }
    };
})();

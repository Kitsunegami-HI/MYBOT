/*
 * MyBot · 浏览器端五元音口型（a / i / u / e / o）
 * ------------------------------------------------------------------
 * 思路参考 hecomi/uLipSync、mrxz/wLipSync：不再只按音量决定“嘴张多大”，
 * 而是从频谱里估计前两个共振峰 F1 / F2，和五个元音的典型共振峰比较，得到 aa/ih/ou/ee/oh 的混合权重；
 * 音量只决定整体张嘴幅度。只用 Web Audio API 的 AnalyserNode，不需要 WASM。
 *
 * 用法（vrm_viewer.html）：
 *   const lip = new MyBotVowelLipSync.AudioLipSync(opts);
 *   lip.play(url, startAtEpochMs);   // 下载 TTS 音频并在约定时刻开始分析（可选择静音）
 *   const w = lip.sample(dt);        // 每帧调用，返回 {aa, ih, ou, ee, oh}；没在分析时返回 null
 *
 * 纯函数 estimateVowels() 不依赖浏览器，可在 Node 里单独测试（见 tests/test_avatar_upgrade.py）。
 */
(function (root) {
  'use strict';

  const VISEMES = ['aa', 'ih', 'ou', 'ee', 'oh'];
  // 成年女声的典型共振峰（Hz）。男声/童声用 formantScale 整体缩放
  const VOWEL_FORMANTS = { aa: [850, 1300], ih: [320, 2400], ou: [360, 1350], ee: [520, 2000], oh: [520, 880] };

  const DEFAULTS = {
    gain: 1.0, minOpen: 0.0, noiseFloorDb: -45, dynamicRangeDb: 30,
    attack: 0.035, release: 0.09, useVowels: true, formantScale: 1.0,
    vowelSharpness: 6.0, vowelSmoothing: 0.05, volume: 0.0, fftSize: 2048,
  };

  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

  /** 音量（dBFS）→ 张嘴程度 0~1 */
  function openFromLevel(levelDb, o) {
    o = Object.assign({}, DEFAULTS, o || {});
    if (!(levelDb > o.noiseFloorDb)) return 0;
    let open = clamp((levelDb - o.noiseFloorDb) / o.dynamicRangeDb, 0, 1) * o.gain;
    if (open > 0.01) open = Math.max(open, o.minOpen);
    return clamp(open, 0, 1);
  }

  /** 平滑后的频谱里，在 [lo, hi] Hz 范围找能量最大的频率 */
  function peakIn(power, binHz, lo, hi) {
    const a = Math.max(1, Math.floor(lo / binHz)), b = Math.min(power.length - 1, Math.ceil(hi / binHz));
    let best = -1, bestV = -Infinity;
    for (let i = a; i <= b; i++) if (power[i] > bestV) { bestV = power[i]; best = i; }
    return best < 0 ? null : best * binHz;
  }

  /**
   * 由频谱估计五元音权重（各权重之和为 1）。
   * freqDb：AnalyserNode.getFloatFrequencyData 的结果（dB），长度 fftSize/2
   * 返回 {weights:{aa..oh}, f1, f2}；频谱为空时 weights 全给 aa
   */
  function estimateVowels(freqDb, sampleRate, fftSize, o) {
    o = Object.assign({}, DEFAULTS, o || {});
    const binHz = sampleRate / fftSize;
    const n = freqDb.length;
    const lin = new Float64Array(n);
    for (let i = 0; i < n; i++) lin[i] = Number.isFinite(freqDb[i]) ? Math.pow(10, freqDb[i] / 10) : 0;
    // 约 150Hz 宽的滑动平均，抹掉基频谐波的细齿，留下共振峰包络
    const half = Math.max(1, Math.round(75 / binHz));
    const sm = new Float64Array(n);
    let acc = 0;
    for (let i = 0; i < Math.min(n, half); i++) acc += lin[i];
    for (let i = 0; i < n; i++) {
      if (i + half < n) acc += lin[i + half];
      if (i - half - 1 >= 0) acc -= lin[i - half - 1];
      sm[i] = acc;
    }
    const s = o.formantScale || 1;
    const f1 = peakIn(sm, binHz, 220 * s, 1000 * s);
    const weights = { aa: 1, ih: 0, ou: 0, ee: 0, oh: 0 };
    if (f1 == null || !(sm[Math.round(f1 / binHz)] > 0)) return { weights, f1: null, f2: null };
    const f2 = peakIn(sm, binHz, Math.max(f1 + 250, 650 * s), 3000 * s);
    if (f2 == null) return { weights, f1, f2: null };
    let sum = 0;
    const d = {};
    for (const k of VISEMES) {
      const [v1, v2] = VOWEL_FORMANTS[k];
      // 对数频率距离：F1 比 F2 更能区分开口度，权重更高
      const a = Math.log(f1 / (v1 * s)) / 0.35, b = Math.log(f2 / (v2 * s)) / 0.45;
      d[k] = a * a + b * b;
    }
    const minD = Math.min(...VISEMES.map((k) => d[k]));
    for (const k of VISEMES) { weights[k] = Math.exp(-(d[k] - minD) * o.vowelSharpness * 0.5); sum += weights[k]; }
    for (const k of VISEMES) weights[k] /= sum;
    return { weights, f1, f2 };
  }

  /** 时域 RMS → dBFS */
  function levelDb(samples) {
    let s = 0;
    for (let i = 0; i < samples.length; i++) s += samples[i] * samples[i];
    const rms = Math.sqrt(s / Math.max(1, samples.length));
    return rms > 0 ? 20 * Math.log10(rms) : -120;
  }

  class AudioLipSync {
    constructor(opts) {
      this.o = Object.assign({}, DEFAULTS, opts || {});
      let f = Math.round(Math.log2(this.o.fftSize || 2048));
      this.o.fftSize = 1 << clamp(f, 8, 13);
      this.ctx = null; this.analyser = null; this.source = null;
      this.open = 0; this.vowel = { aa: 1, ih: 0, ou: 0, ee: 0, oh: 0 };
      this.activeUntil = 0; this.blocked = false; this.lastError = '';
      this.onBlocked = null;
    }

    ensureContext() {
      if (this.ctx) return this.ctx;
      const AC = root.AudioContext || root.webkitAudioContext;
      if (!AC) throw new Error('浏览器不支持 Web Audio');
      this.ctx = new AC();
      this.analyser = this.ctx.createAnalyser();
      this.analyser.fftSize = this.o.fftSize;
      this.analyser.smoothingTimeConstant = 0.4;
      this.out = this.ctx.createGain();
      this.out.gain.value = clamp(+this.o.volume || 0, 0, 1);
      this.analyser.connect(this.out);
      this.out.connect(this.ctx.destination);
      this.freq = new Float32Array(this.analyser.frequencyBinCount);
      this.time = new Float32Array(this.analyser.fftSize);
      // 普通浏览器要用户点一下页面才允许出声/分析；OBS 浏览器源默认允许
      const resume = () => { if (this.ctx.state !== 'running') this.ctx.resume().catch(() => {}); };
      root.addEventListener && root.addEventListener('pointerdown', resume);
      root.addEventListener && root.addEventListener('keydown', resume);
      return this.ctx;
    }

    /** 下载并在 startAtMs（本机墙钟毫秒）播放这段音频；成功返回 true，失败返回 false（调用方改用服务端口型） */
    async play(url, startAtMs) {
      try {
        const ctx = this.ensureContext();
        if (ctx.state !== 'running') { try { await ctx.resume(); } catch (_) { /* 等用户点击 */ } }
        if (ctx.state !== 'running') {
          this.blocked = true;
          if (this.onBlocked) this.onBlocked();
          return false;
        }
        this.blocked = false;
        const resp = await fetch(url, { cache: 'no-store' });
        if (!resp.ok) throw new Error('HTTP ' + resp.status);
        const buf = await ctx.decodeAudioData(await resp.arrayBuffer());
        if (this.source) { try { this.source.stop(); } catch (_) {} }
        const src = ctx.createBufferSource();
        src.buffer = buf;
        src.connect(this.analyser);
        const wait = Number.isFinite(+startAtMs) ? (+startAtMs - Date.now()) / 1000 : 0;
        if (wait >= 0) src.start(ctx.currentTime + wait);
        else if (-wait < buf.duration) src.start(0, -wait);     // 已经晚了：跳过晚掉的部分，保证和声音对齐
        else return false;
        this.source = src;
        this.activeUntil = performance.now() / 1000 + Math.max(0, wait) + buf.duration + 0.3;
        src.onended = () => { if (this.source === src) this.source = null; };
        return true;
      } catch (e) {
        this.lastError = String((e && e.message) || e);
        return false;
      }
    }

    /** 是否正在由浏览器分析（期间应忽略服务端推来的口型权重） */
    get active() { return performance.now() / 1000 < this.activeUntil; }

    /** 每帧调用：返回平滑后的 {aa, ih, ou, ee, oh}；不在分析时返回 null */
    sample(dt) {
      if (!this.active || !this.analyser) return null;
      this.analyser.getFloatTimeDomainData(this.time);
      const target = openFromLevel(levelDb(this.time), this.o);
      const tc = target > this.open ? this.o.attack : this.o.release;
      this.open += (target - this.open) * (1 - Math.exp(-dt / Math.max(0.005, tc)));
      if (this.o.useVowels && target > 0.02) {
        this.analyser.getFloatFrequencyData(this.freq);
        const { weights } = estimateVowels(this.freq, this.ctx.sampleRate, this.analyser.fftSize, this.o);
        const k = 1 - Math.exp(-dt / Math.max(0.005, this.o.vowelSmoothing));
        for (const v of VISEMES) this.vowel[v] += (weights[v] - this.vowel[v]) * k;
      }
      const out = {};
      const w = this.o.useVowels ? this.vowel : { aa: 1, ih: 0, ou: 0, ee: 0, oh: 0 };
      for (const v of VISEMES) out[v] = clamp(this.open * w[v], 0, 1);
      return out;
    }

    stop() {
      if (this.source) { try { this.source.stop(); } catch (_) {} }
      this.source = null; this.activeUntil = 0; this.open = 0;
    }
  }

  const api = { VISEMES, VOWEL_FORMANTS, DEFAULTS, estimateVowels, openFromLevel, levelDb, AudioLipSync };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  root.MyBotVowelLipSync = api;
})(typeof window !== 'undefined' ? window : globalThis);

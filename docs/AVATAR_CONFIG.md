# 虚拟形象配置与兜底说明（口型 / 表情 / 动作）

## 1. 配置放在哪里

| 层级 | 文件 | 说明 |
|---|---|---|
| ① 内置默认 | `core/avatar_settings.py` 的 `DEFAULTS` | 全部可调参数和取值范围都在这里 |
| ② 虚拟形象配置 | `config/avatar_config.yaml` | 随仓库提供，每项都有注释，**推荐在这里调参** |
| ③ 主配置 | `config/agents.yaml` 中的 `vmc / lipsync / expression / vrm` 段 | 控制台保存的值写在这里，优先级最高 |

- 后者覆盖前者，并且是逐项合并：只写想改的那一项就行。
- 改完后在控制台点「重载配置」即可生效，不用重启。VMC 参数有变化时会自动重建发送端；网页 VRM 刷新页面即可生效。
- 所有值都会做类型和范围校验。写错（比如 `port: abc`、`gain: 99`）只会在日志里出现一次警告，然后使用默认值或截断到合法范围，不会导致程序起不来。
- 旧版 `avatar_config.yaml` 的 `avatar:` 段（`vmc_ip`、`enable_blink`、`stream_hz`、`blink_interval_min/max` 等）会自动换算成新配置。
- 新增了 `config/agents.yaml.example`（README 里提到、但之前仓库里没有的主配置示例）。

## 2. 新增 / 改为可配置的参数

### vmc（发给 Warudo / VSeeFace）
| 参数 | 默认 | 说明 / 怎么调 |
|---|---|---|
| `blendshape_style` | vrm0 | 收到数据但嘴/表情不动时，改成 `vrm1` 试试 |
| `expression_names` | {} | 逻辑名 → 模型里的形态键名，例如 `{surprised: Surprised}` |
| `expression_weights` | {} | 各表情强度上限，生气太凶就设 `{angry: 0.6}` |
| `expression_hold` / `expression_tail` | 4.0 / 1.5 | 表情最短保持时间 / 说完话后再保持的时间 |
| `expression_switch_speed` / `expression_fade_speed` | 7 / 3 | 切入、回落的速度，越大越快 |
| `talking_expression_scale` | 0.7 | 说话时表情强度的比例。嘴型变形就调小，表情太淡就调大 |
| `viseme_attack_rate` / `viseme_release_rate` | 35 / 18 | 嘴张开、闭合的速度。嘴“粘”就调大 release |
| `viseme_timeout` | 0.25 | 多久收不到口型数据就自动闭嘴 |
| `auto_blink`、`blink_interval`、`blink_duration`、`double_blink_chance` | true、[2, 5.5]、0.16、0.12 | 眨眼开关、间隔、时长、连眨两下的概率 |
| `full_refresh_interval` | 1.0 | 全量重发间隔：Warudo 后打开或重启后，最多这么久就能恢复 |
| `error_log_interval` | 30 | 发送失败时日志的最短间隔 |
| `send_bones`、`idle_motion`、`breathing`、`gesture_overrides` | false… | 骨骼和手势相关，一般保持关闭 |

### lipsync（口型）
| 参数 | 默认 | 说明 |
|---|---|---|
| `audio_latency` | 0.06 | 嘴比声音快就调大，慢就调小；蓝牙耳机一般 0.15~0.25 |
| `gain` / `min_open` | 1.0 / 0 | 整体张嘴幅度 / 轻声时最小张嘴 |
| `noise_floor_db` / `dynamic_range_db` | -45 / 30 | 静音门限 / 张嘴动态范围 |
| `attack` / `release` | 0.035 / 0.09 | 开合的平滑程度 |
| `use_vowels`、`formant_scale`、`vowel_sharpness` | true、1.0、6 | 元音口型；效果不稳就把 `use_vowels` 关掉，只用 A |
| `fps`、`web_push_fps` | 60、30 | 分析帧率、推给网页的帧率 |
| `fallback` | rhythm | 音频分析失败时的处理：`rhythm` 按音节节奏开合，`off` 不动嘴 |
| `mixer_buffer` | 1024 | 播放缓冲区，越小延迟越低；出现爆音就改成 2048 |

### expression（表情选择）
| 参数 | 默认 | 说明 |
|---|---|---|
| `prompt_hint` | true | 自动告诉 AI 使用 `{{expr:名称}}` |
| `detect` / `detect_threshold` | true / 1.5 | 关键词识别开关和门槛，门槛越大越保守 |
| `default_intensity` | 1.0 | 标签没写强度时使用的强度 |
| `hold` / `tail` | 4.0 / 1.5 | 网页端的保持时间 |

### vrm（网页模型）
| 参数 | 说明 |
|---|---|
| `model_path` / `fallback_model` | 模型路径；主模型不存在时用 fallback，再没有就自动用 `static/vrm` 下第一个 `.vrm` |
| `scale`、`x_offset`、`y_offset`、`camera_fov`、`camera_position`、`camera_target`、`light_intensity` | 构图和光照 |
| `look_at` | 视线：`auto`（OBS 页看镜头、调试页跟随鼠标）/ `camera` / `mouse` / `none` |
| `crossfade`、`idle_animation`、`procedural_idle` | 动作过渡时间、待机动作、没有待机文件时是否用程序化待机 |
| `animations` | 动作 ID → `{file, loop}`，可以覆盖或追加 |
| `procedural_fallback` | 动作文件缺失或损坏时的替代：`idle / wave / nod / shake / dance` |
| `expression_names` / `expression_fallback` | 表情名映射 / 缺失表情的替代 `[表情, 强度]` |
| `jaw_fallback` / `jaw_max_angle` | 模型没有口型表情时，用下巴骨骼张嘴 |
| `talking_expression_scale`、`relax_expression_overrides` | 同 vmc；后者把 VRM1 的 `overrideMouth: block` 放宽为 blend |
| `blink_*`、`viseme_*`、`expression_*_speed` | 网页端对应的速度参数 |
| `libs` | 自定义 three.js / three-vrm 的加载地址 |

## 3. 兜底行为

| 情况 | 现在的表现 |
|---|---|
| **Warudo 没开 / 晚开 / 重启** | UDP 不需要连接，数据照常发送；Warudo 打开后，最多 1 秒（`full_refresh_interval`）恢复完整状态，**不用重启 MyBot** |
| **IP 写错、主机名解析失败、网卡断开** | 发送错误只计数，按 `error_log_interval` 间隔打印日志；表情和口型照常推给网页。`/api/avatar/status` 能看到错误次数和最近一次错误 |
| VMC 发送端创建失败 | `vmc` 置空，记录错误，其他功能不受影响 |
| VMC 配置改了 | 「重载配置」时自动关闭旧发送端、建立新的 |
| 控制台「VMC 测试」 | 优先复用主发送端（另开一个发送端会和主发送端互相覆盖，表情一闪就没）；测试内容为开心表情 + A/I/U/E/O，有发送错误会直接提示 |
| **没有声卡 / 音频设备被占用** | 不出声，但按文字长度估算时长，用节奏口型让皮套照常“说话”；错误只记录一次 |
| 音频分析失败（如缺少 numpy） | 按 `lipsync.fallback` 处理：节奏口型或不动嘴 |
| **模型缺少某个表情** | 按 `vrm.expression_fallback` 用替代表情（例如惊讶 → 淡淡的开心）；没有替代就忽略，**不会清掉当前表情**。调试页按钮上带 ✗ 的就是缺失的表情 |
| 模型缺少部分口型 | 缺的口型合并到 `aa` |
| 模型没有任何口型表情 | 用下巴骨骼张嘴（`jaw_fallback`）；连下巴骨骼也没有时，面板会提示“口型模式：无” |
| 模型没有 `blink` | 改用 `blinkLeft + blinkRight` |
| **动作文件不存在** | 动作表中的条目自动改成程序化替代（挥手、点头、摇头、摇摆、待机），调试页按钮带 * |
| 动作文件损坏 / 不是 vrma | 加载失败后改用替代动作，记入“动作加载失败”，不再重复加载 |
| 没有待机动作文件 | 程序化待机：手臂放下、呼吸、轻微摇头（`procedural_idle: false` 时保持 T-Pose） |
| 未知动作 ID | 忽略；AI 调用 `play_animation` 时会得到可用动作列表 |
| **模型文件不存在** | 按 `fallback_model` → `static/vrm` 下第一个 `.vrm` 的顺序查找；都没有时页面会明确提示 |
| 模型加载失败 | 调试页显示错误；OBS 页显示全屏错误提示（不会只是一片透明） |
| **CDN 打不开**（离线 / 被墙） | 20 秒后页面提示“前端库加载失败”，并说明如何改用本地库 |
| WebSocket 断开 | 模型继续待机；自动重连，间隔 1 秒逐步增加到 15 秒 |
| 配置值非法 | 警告一次，使用默认值或截断到合法范围 |

## 4. 离线使用（不依赖 CDN）

把下面几个文件下载到对应位置，页面会**自动改用本地文件**（也可以用 `vrm.libs` 指定其它地址）：

| 文件 | 放到 |
|---|---|
| three@0.169.0 `build/three.module.js` | `static/lib/three/build/three.module.js` |
| three@0.169.0 `examples/jsm/`（整个目录，至少要有 `loaders/GLTFLoader.js`、`controls/OrbitControls.js` 及其依赖的 `utils/`） | `static/lib/three/examples/jsm/` |
| @pixiv/three-vrm@3 `lib/three-vrm.module.min.js` | `static/lib/three-vrm/three-vrm.module.min.js` |
| @pixiv/three-vrm-animation@3 `lib/three-vrm-animation.module.min.js` | `static/lib/three-vrm-animation/three-vrm-animation.module.min.js` |

可以用 npm 获取：`npm pack three@0.169.0 @pixiv/three-vrm@3 @pixiv/three-vrm-animation@3`，解压后复制。

## 5. 推荐的调参顺序

1. 打开 `/vrm-viewer`：看黄色提示里缺哪些表情和口型；点“口型测试”和各个表情、动作按钮确认效果。
2. 控制台“VMC 测试”：确认 Warudo 里有开心表情和 A/I/U/E/O 口型。没有的话调 `vmc.blendshape_style` 或 `vmc.expression_names`。
3. 让 AI 说一段话：嘴和声音不同步就调 `lipsync.audio_latency`；张嘴太小或太大就调 `gain` / `dynamic_range_db`。
4. 表情太凶或太淡：调 `expression_weights` 和 `talking_expression_scale`；切换太快或太慢：调 `expression_*_speed` 和 `hold`。
5. 打开 `/api/avatar/status`（需要登录控制台），确认没有发送错误、网页端没有缺失项。

## 五元音口型、动作标签、视线与思考动作（2026-12）

参考 pixiv/three-vrm、hecomi/uLipSync、mrxz/wLipSync、tegnike/aituber-kit、moeru-ai/airi 的做法：

- **浏览器五元音口型**（`lipsync.web_mode: browser`，默认）：每段 TTS 音频会经 `/api/avatar/tts_audio/<一次性令牌>`
  发给 VRM 页面，页面用 Web Audio `AnalyserNode` 取频谱，估计共振峰 F1/F2 并与 a/i/u/e/o 典型值比较得到五个元音权重，
  音量只决定张嘴幅度（`static/ui/vowel-lipsync.js`）。本机与网页约定同一开始时刻（`browser_lead`），默认网页静音只做分析。
  浏览器禁止音频或下载失败时自动退回服务端推送的权重。
- **动作标签**：AI 回复里的 `[wave]`、`[nod]` 等按 `vrm.action_tags` 查表得到动作 ID，在念到那一段时播放；
  标签不会被 TTS 念出来，也不会出现在聊天/弹幕文字里。只有登记过的标签会被处理。
- **思考动作**：等 AI 回复期间推送 `{"type":"thinking"}`，网页播放 `vrm.thinking_animation`（默认程序化 `think`）。
- **视线 / 眨眼**：`look_at_speed`、`mouse_idle_return`、`saccade*`、`auto_blink`、`double_blink_chance`。

所有新配置项都在 `config/avatar_config.yaml` 里有注释；填错只会在日志里警告并使用默认值。

# 虚拟形象接口与页面用法

除特别说明外，接口都需要登录控制台（Cookie）或在请求头带 `X-MyBot-Token`。

## 页面

| 地址 | 免登录 | 用途 |
|---|---|---|
| `/vrm` | 是 | OBS 浏览器源：透明背景、视线看镜头、不能拖动镜头。需要 `vrm.enabled: true` |
| `/vrm-viewer` | 是 | 调试页：显示状态和缺失项，有动作、表情、口型测试、眨眼按钮，可以拖动镜头 |

两个页面都支持 URL 参数：`model`（如 `/static/vrm/xx.vrm`）、`scale`、`xOffset`、`yOffset`、`crossfade`、`talkingExpressionScale`、`lookAt`（camera / mouse / none）、`ui`（0 隐藏面板）。

OBS 设置建议：浏览器源宽高设为画布大小；**不要**勾选「源不可见时关闭」，否则每次切场景都会重新加载模型。

## HTTP 接口

### `POST /api/avatar/control`
```json
{"expression": "happy", "weight": 0.8, "animation": "greet", "mouth_open": 0.5}
```
每个字段都是可选的：
- `expression`：同时发给 Warudo 和网页。名字会自动规范化（joy / smile / 开心 → happy）。
- `animation`：动作 ID（见下一个接口），只作用于网页模型。
- `mouth_open`：张嘴程度 0~1，只作用于网页（调试用）。

### `GET /api/avatar/animations`（免登录）
返回动作表：
```json
{"idle": {"url": "/static/vrm/idle_loop.vrma", "loop": true, "fallback": "idle"},
 "greet": {"procedural": "wave", "loop": false, "missing_file": "static/vrm/greet.vrma"},
 "nod": {"procedural": "nod", "loop": false}}
```
`procedural` 表示该动作会用程序化动作播放：要么文件缺失，要么本身就是内置的 wave / nod / shake。

### `GET /api/avatar/status`
排查问题用，返回：
- `agent.vmc`：发送目标、是否在运行、已发包数、错误次数、最近一次错误、当前表情。
- `agent.audio_output`：音频设备状态。
- `viewers`：当前打开的网页 VRM 回报的状态，包括模型是否加载、缺失的表情和口型、口型模式（visemes / partial / jaw / none）、加载失败的动作。
- `vrm.resolved_model`：实际使用的模型文件。
- `animations` / `animations_missing_file`：动作表，以及缺少文件的动作。

### `GET /api/avatar/state`（免登录）
最近一次的表情和动作等状态。

### `POST /api/vmc/test`
```json
{"ip": "127.0.0.1", "port": 39539}
```
向 Warudo 发送 3 秒：开心表情 + A/I/U/E/O 口型。注意：UDP 发出去不代表对方收到了，请以 Warudo 画面为准。

## WebSocket `/ws/vmc`（免登录）

服务端 → 页面：
| type | 字段 | 说明 |
|---|---|---|
| `expression` | `name`、`weight`、`hold`、`tail` | 切换表情 |
| `lipsync` | `weights: {aa, ih, ou, ee, oh}` | 口型，说话时约 30 帧/秒 |
| `animation` | `name` | 播放动作 |
| `speaking` | `value` | 开始 / 结束说话 |
| `bone` / `blendshape` | VMC 原始数据 | 外部动捕经 UDP 39540 端口中继过来的数据 |

页面 → 服务端：
| type | 说明 |
|---|---|
| `viewer_status` | 页面在连接时、状态变化时以及每 30 秒回报一次，内容见 `/api/avatar/status` 的 `viewers` |

外部动捕（例如面捕软件）可以把 VMC 数据发到本机 UDP `vmc.relay_port`（默认 39540），网页模型会跟随；此时动作播放暂停，没有数据 0.5 秒后恢复。

## AI 回复中的标签

| 标签 | 作用 |
|---|---|
| `{{expr:happy}}`、`{{expr:sad:0.6}}` | 从这里开始切换表情（可带强度），**和语音同步**。名字可以是 neutral / happy / angry / sad / relaxed / surprised，也接受常见同义词 |
| `{{anim:greet}}` | 播放动作。若是 Warudo 手势名（wave_right 等），且 `vmc.send_bones: true`，也会驱动 Warudo |

标签不会被念出来，也不会出现在聊天回复或弹幕里。

## 工具

`play_animation(animation_id)`：AI 可以调用的动作工具。动作文件缺失时会提示“用简化动作代替”；ID 不存在时返回可用动作列表。

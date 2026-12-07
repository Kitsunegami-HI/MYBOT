# 虚拟形象调参速查（口型 / 表情 / 动作）

参数写在 `config/avatar_config.yaml`，每项都有注释。`config/agents.yaml` 中的同名项会覆盖它，只写想改的那一项即可。
改完后在控制台点「重载配置」生效；网页 VRM 刷新页面生效。写错的值会在日志里警告一次，然后用默认值（或截断到合法范围）。

`vmc.*` 作用于 Warudo，`vrm.*` 作用于网页模型（`/vrm`、`/vrm-viewer`），两边的同名参数含义相同。

## 口型

| 参数 | 默认 | 调大 | 调小 |
|---|---|---|---|
| `lipsync.audio_latency` | 0.06 秒 | 嘴动得更晚（嘴比声音快时调大；蓝牙耳机约 0.15~0.25） | 嘴动得更早 |
| `lipsync.gain` | 1.0 | 整体张嘴更大 | 整体张嘴更小 |
| `lipsync.min_open` | 0 | 轻声时也明显张嘴（0.1~0.2） | 轻声时几乎不动 |
| `lipsync.noise_floor_db` | -45 | 更多底噪被当成静音（TTS 有底噪、静音时嘴还在动时调大，如 -40） | 更小的声音也会张嘴 |
| `lipsync.dynamic_range_db` | 30 | 要更大声才会全张，嘴整体偏小 | 稍大声就全张，嘴整体偏大 |
| `lipsync.attack` | 0.035 秒 | 张嘴更慢、更柔 | 张嘴更快、更跟字 |
| `lipsync.release` | 0.09 秒 | 闭嘴更慢，字间不容易合上 | 闭嘴更快，更“咬字”，太小会抖 |
| `lipsync.use_vowels` | true | — | 设为 false 只用 A 口型，最稳妥 |
| `lipsync.formant_scale` | 1.0 | 适合声音更尖的（童声约 1.15） | 适合低沉的声音（男声约 0.85） |
| `lipsync.vowel_sharpness` | 6.0 | 每一刻更接近单一口型，对比更鲜明 | 几个口型混合，更柔和但辨识度低 |
| `lipsync.vowel_smoothing` | 0.05 秒 | 口型形状变化更柔和，快语速时跟不上 | 更灵敏，但容易抖动 |
| `lipsync.web_push_fps` | 30 | 网页口型更顺滑，网络占用更多 | 更省资源，口型略跳 |
| `lipsync.mixer_buffer` | 1024 | 不容易爆音，但声音延迟变大（需要配合加大 audio_latency） | 延迟更低，太小会爆音 |
| `lipsync.fallback` | rhythm | — | 音频分析失败时，`rhythm` 按节奏开合，`off` 不动嘴 |
| `vmc/vrm.viseme_attack_rate` | 35 | 口型目标值到达得更快 | 更平滑、略迟钝 |
| `vmc/vrm.viseme_release_rate` | 18 | 收嘴更快（嘴“粘”着时调大） | 收嘴更慢、更柔 |
| `vmc.viseme_timeout` / `vrm.viseme_timeout` | 0.25 / 0.3 秒 | 数据断流时嘴保持更久 | 断流后更快闭嘴 |
| `vrm.jaw_max_angle` | 0.25 弧度 | 用下巴骨骼代替口型时，张得更大 | 张得更小 |

## 表情

| 参数 | 默认 | 调大 | 调小 |
|---|---|---|---|
| `vmc.expression_hold` / `expression.hold` | 4.0 秒 | 表情最短停留更久（0 = 一直保持到下一个表情） | 更快回到中性 |
| `vmc.expression_tail` / `expression.tail` | 1.5 秒 | 说完话后表情停留更久 | 说完很快回到中性 |
| `vmc/vrm.expression_switch_speed` | 7 | 切换更干脆 | 切换更缓慢、有过渡感 |
| `vmc/vrm.expression_fade_speed` | 3 / 4 | 回到中性更快 | 回落更慢、更自然 |
| `vmc/vrm.talking_expression_scale` | 0.7 | 说话时表情更明显（太大可能和口型叠加，嘴变形） | 说话时表情更淡、嘴型更干净 |
| `vmc.expression_weights` | {} | — | 给单个表情设上限，如 `{angry: 0.6}` 让生气不那么凶 |
| `expression.default_intensity` | 1.0 | `{{expr:xx}}` 没写强度时更强 | 更含蓄 |
| `expression.detect_threshold` | 1.5 | 关键词识别更保守，少切表情 | 更容易根据关键词切换（也更容易误判） |
| `expression.detect` | true | — | 设为 false 只听 AI 的 `{{expr}}` 标签 |
| `expression.prompt_hint` | true | — | 设为 false 不再自动提示 AI 使用表情标签 |
| `vmc/vrm.blink_interval` | [2.0, 5.5] 秒 | 眨眼更少 | 眨眼更频繁 |
| `vmc/vrm.blink_duration` | 0.16 秒 | 眨眼更慢、像犯困 | 眨眼更快 |
| `vmc.double_blink_chance` | 0.12 | 更常连眨两下 | 几乎不连眨 |
| `vmc.expression_names` / `vrm.expression_names` | {} | — | 把逻辑名对到模型里的实际名字，如 `{surprised: Surprised}` |
| `vrm.expression_fallback` | 惊讶→开心 0.35，放松→开心 0.5 | 强度越大，替代表情越明显 | — |

## 动作

| 参数 | 默认 | 调大 | 调小 |
|---|---|---|---|
| `vrm.crossfade` | 0.4 秒 | 动作切换过渡更长、更顺 | 切换更干脆，太小会有跳变 |
| `vrm.idle_animation` | idle | — | 换成别的动作 ID 作为待机 |
| `vrm.procedural_idle` | true | — | 设为 false：没有待机动作文件时保持 T-Pose |
| `vrm.animations` | {} | — | 动作 ID → `{file, loop}`，可以追加或替换动作 |
| `vrm.procedural_fallback` | greet→wave、dance*→dance… | — | 动作文件缺失时用哪个程序化动作代替 |
| `vmc.send_bones` | false | — | 设为 true 时由本程序驱动 Warudo 的头、身体和手臂（一般不建议） |
| `vmc.gesture_overrides` | {} | — | 微调手势角度（度），仅在 send_bones 开启时有效 |
| `vmc.stream_hz` | 60 | 发给 Warudo 的动作更顺 | 低配电脑可改为 30 |

## 建议的调法

1. 先打开 `/vrm-viewer` 点“口型测试”和各个表情按钮，确认模型本身有这些表情。
2. 让 AI 说一段话，用 `audio_latency` 对齐嘴和声音；用 `gain` / `dynamic_range_db` 调张嘴大小。
3. 嘴发抖就加大 `release` 和 `vowel_smoothing`；嘴“粘着”不合就加大 `viseme_release_rate`。
4. 带表情说话时嘴变形，就调小 `talking_expression_scale`；表情太凶就用 `expression_weights` 限制强度。

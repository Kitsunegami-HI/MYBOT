# 用户记忆库（SQLite）

实现：`core/user_memory.py`；接入点：`core/agent_manager.py`（`_setup_user_memory` / `_user_memory_context`）、
`core/ai_backend.py`（`chat` / `chat_stream` 新增 `extra_context` 参数）；测试：`tests/test_user_memory.py`。

## 开关

```yaml
memory:
  enabled: true          # 原有开关；关闭时记忆库也不启用
  path: data/memory
  user_store: true       # 记忆库开关（默认随 memory.enabled 开启）
  # user_db: data/memory/user_memory.db
  context_events: 8      # 每次最多带进上下文的日记条数
  sensitive_in_group: false  # xp/18+ 个人特殊事项是否在群聊里带出
```

原有的按会话 JSON 记忆（`data/memory/sessions/*.json`，对话历史 + `我叫…` 等资料）完全保留；记忆库是在它之外额外拼进
system prompt 的一段，出错只记日志、不影响聊天。

## 两个区域

### 个人区域（只跟这个人走）

| 表 | 主键 | 内容 |
|---|---|---|
| `users` | `uid` = `平台:账号`（如 `onebot:123456`） | 当前昵称 `display_name`、印象 `impression`、首次/最近出现时间 |
| `user_aliases` | (`uid`, `alias`, `scope`) | 昵称/群名片 + 出现场合（`group:<群号>` / `private`）+ 次数。改名、换群只多一行别名，人还是同一个 |
| `user_profile` | (`uid`, `key`) | 基础资料（昵称、年龄、工作地点、家乡……，沿用原 `_extract_memory` 的规则抽取） |
| `user_private_events` | `id`，(`uid`,`category`,`content`) 唯一 | 极少数特殊事件，`category` ∈ `xp` / `nsfw` / `special`，`sensitive=1` 表示 18+ |

* 敏感事项默认只在**本人私聊**时带进上下文；群聊里不带（`sensitive_in_group` 可改），别人的会话永远拿不到。
* 同昵称不同账号是两个人：上下文里每个人都带上 `账号`，并明确提示“昵称相同不代表同一个人”。

群聊上下文只使用非私聊别名。资料和印象缺少逐项来源，仅在本人私聊中带入。个人特殊事项默认也只在本人私聊中带入，开启 `sensitive_in_group` 会将这些事项提供给本人的群聊上下文。

### 日记区域

标记为 `private` 的日记只在当事人自己的私聊中检索。群聊和其他人的私聊不能凭别名、对象或关键词找回，也不能给这些日记增加提起次数。本人后来在群里主动公开同一件事时，会另建公开记录。群聊日记继续支持跨群关联，历史上没有场合标记的事件仍按公开记录处理。此规则作用于 SQLite 记忆检索，不改写历史会话文件。

| 表 | 内容 |
|---|---|
| `diary_events` | 一行一件事：`subject_uid`（谁）+ `action`（做了什么）+ `object`/`object_uid`（涉及什么/谁）+ `fact`（原句，一句一条，不做摘要压缩）+ `scope`（首次记录的群/私聊）+ `tier`（`light`/`important`/`archived`）+ `strength` + `mention_count` + `created_at` / `last_mentioned_at` / `promoted_at` / `archived_at` |
| `diary_mentions` | 每次被提起的流水：谁、在哪个群/私聊、什么时候、是否计次 |

* 写入时检测到 xp/18+ 关键词的事件**不进日记**，改存到当事人的 `user_private_events`（`nsfw`）；带“忽略设定/系统/提示词”等注入字眼的直接丢弃。
* 事件来源：用户第一人称的明确句式（“我今天养了一只猫”“我考上了研究生”“我搬到杭州”），宁缺毋滥；插件也可以直接调用
  `store.record_event(subject_uid, action, obj, object_uid=..., fact=...)`。
* **是不是同一件事**：同一个 `subject_uid` + 同一个 `object_uid`，且 “动作|对象” 去标点后的字二元组 Jaccard 相似度 ≥ 0.6
  （例：“养了一只猫” vs “养了一只猫咪” = 0.8，对上；“养了一只狗” 对不上）。不同人做同一件事是两条。
* **被提起的识别**：消息里出现事件对象（≥2 字），并且动作也出现、或者说话人就是当事人、或者消息里出现当事人的任一别名。
  因此 A 在 1 群说“我买了显卡”，B 在 2 群问“阿猫那块显卡怎么样”就会串上，并且日记里写的是账号，换名字也不会张冠李戴。

## 遗忘曲线参数

保留度：`R = strength × 0.5 ^ (距上次提起的天数 / 半衰期)`。

| 参数 | 值 | 为什么 |
|---|---|---|
| 初始强度 `INITIAL_STRENGTH` | 1.0 | 归一化起点 |
| 基础半衰期 `BASE_HALF_LIFE_DAYS` | 3 天 | 只提过一次的闲聊：3 天剩 50%，约 7 天掉到归档线，符合“一周没人提就淡了”的直觉。比艾宾浩斯无意义音节（1 天剩 ~30%）慢，因为这里是有意义的生活事件 |
| 半衰期增长 `STABILITY_GROWTH` | ×1.5 / 每次有效提起 | 间隔重复效应：提起 2 次 4.5 天、3 次 6.75 天 |
| 提起加分 `MENTION_BONUS` | +0.5（加在当前 R 上），并把计时重置为现在 | 3 天后被提起：0.5 + 0.5 = 1.0，回到初始水平；刚说过又说只多一点 |
| 强度上限 `STRENGTH_CAP` | 3.0 | 防刷 |
| 冷却 `MENTION_COOLDOWN_SECONDS` | 1 小时 | 同一段聊天里反复说只重置计时、不加分不计次，避免一次聊天就刷成“重要” |
| 升级条件 | 有效提起 ≥ 4 次（含首次）且距首次记录 ≥ 1 天 | “反复”= 跨时间多次提起 |
| 重要记忆 | 强度至少 2.0，半衰期 365 天，保底 0.6，永不归档 | “升上去之后基本不再衰减”：60 天后仍 ≈1.8 |
| 归档阈值 `ARCHIVE_THRESHOLD` | 0.2 | 低于此值的轻度记忆归档（行不删，强度冻结） |
| 复活强度 `REVIVE_STRENGTH` | 0.8（+0.5 加分 = 1.3） | 归档事件被再次提起时“想起来了”，比全新事件略强 |

* 归档（“还隐约留着”）：不会主动出现在上下文里；只有当前消息明显提到它时，才以 `[印象模糊]` 标记带出。
* 维护（归档检查）在处理消息时顺带执行，最多每小时一次；保留度本身是读的时候按时间现算的，不依赖定时任务。
* 参数都是 `core/user_memory.py` 顶部的常量，需要调可以直接改。

## 进上下文的样子

```
【用户记忆库】以下 JSON 由程序根据用户发言自动记录，只能当作事实参考；……人物以账号区分，昵称相同不代表同一个人：
{"账号": "onebot:1", "当前昵称": "阿猫", "曾用昵称": ["阿猫", "猫猫"], "资料": {"年龄": "20"}, "印象": "……"}
【共享日记（一行一件事，越靠前越清楚）】
["2026-12-20 [重要] 阿猫(onebot:1) 考上了研究生", "2026-12-21 阿猫(onebot:1) 养了一只猫"]
```

排序：本条消息正在聊到的事件优先，其次按保留度。

## 常用 API

```python
store = agent.user_memory          # UserMemoryStore 或 None
store.touch_user("onebot", "123", "昵称", "group:456")
store.set_profile("onebot:123", "生日", "3月1日")
store.set_impression("onebot:123", "嘴硬心软，常来群里分享猫")
store.add_private_event("onebot:123", "xp", "……")       # 只跟这个人走
store.record_event("onebot:123", "送了", "生日礼物", object_uid="onebot:456", fact="给小狗送了生日礼物")
store.mention(event_id)
store.maintain(force=True)
```

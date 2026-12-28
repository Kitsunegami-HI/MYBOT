# MyBot 插件格式规范

接口版本：`api_version: 1`。写法示例和教程见[插件开发指南](PLUGIN_GUIDE.md)；两份文档不一致时以本文为准。

## 1. 目录结构

推荐用文件夹插件，ZIP 安装也只接受这种格式：

```text
plugins/
└── my_plugin/            文件夹名就是插件 id
    ├── plugin.json       必需：清单
    ├── main.py           必需：入口，可用 entry 改名
    ├── README.md         建议：用法说明
    └── helper.py         可选：入口里用 from .helper import x 引用
```

只有一个文件的小插件可以写成 `plugins/<id>.py`，清单写在 `__plugin__` 里（见第 3 节）。

- `id` 只能用小写字母、数字和下划线，以字母开头，长 2~48 位，不能是 `storage` 或 `configs`。
- `_` 或 `.` 开头的文件和文件夹不会加载。
- 不要把运行数据写进插件文件夹。配置在 `plugins/configs/<id>.json`，存储在 `plugins/storage/<存储名>.json`，都不进 Git。

## 2. 清单 plugin.json

```json
{
  "api_version": 1,
  "id": "my_plugin",
  "name": "我的插件",
  "version": "1.0.0",
  "description": "一句话说明它做什么。",
  "author": "作者",
  "homepage": "https://example.com/my_plugin",
  "license": "MIT",
  "entry": "main.py",
  "priority": 100,
  "requirements": ["httpx>=0.27"],
  "commands": {"/hello": "打个招呼"},
  "config_schema": {
    "type": "object",
    "properties": {
      "greeting": {"type": "string", "title": "问候语", "default": "你好！"}
    }
  }
}
```

| 字段 | 必填 | 说明 |
|---|---|---|
| `api_version` | 是 | 目前是 `1`。比 MyBot 支持的版本高时拒绝加载 |
| `id` | 是 | 必须和文件夹名一致 |
| `name`、`version`、`description` | 是 | 显示在插件面板。版本号建议用 `主.次.修订` |
| `author`、`homepage`、`license` | 否 | 主页必须以 `http://` 或 `https://` 开头 |
| `entry` | 否 | 入口文件，默认 `main.py`，只能放在插件文件夹最外层 |
| `priority` | 否 | 0~1000，默认 100，小的先处理消息。AI 对话插件是 1000 |
| `requirements` | 否 | 依赖的 Python 包。面板只检查有没有安装，不核对版本，也不会自动安装 |
| `commands` | 否 | 命令说明，只用于显示。实际命令以代码里的 `__commands__` 为准 |
| `config_schema` | 否 | 配置项，见第 4 节 |

不认识的字段会被忽略。清单有错时插件不加载，原因显示在面板上。

## 3. 单文件插件

`__plugin__` 的字段和 `plugin.json` 相同，都是选填，`id` 取文件名。面板不运行代码就能读取它，所以只能写固定值，不能写变量或函数调用。

```python
__plugin__ = {
    "name": "在线检查",
    "version": "1.0.0",
    "description": "发送 /ping，机器人在线就会回复。",
}
```

没有 `__plugin__` 的旧插件照常加载，面板用文件开头的说明当简介。`__config_schema__` 和 `__default_config__` 也仍然有效。

## 4. 配置项

`properties` 里的每一项会变成插件配置页上的一个输入框：

| 写法 | 作用 |
|---|---|
| `type` | 必填：`boolean` 开关、`string` 文字、`integer` 整数、`number` 数字、`array` 列表、`object` JSON |
| `title`、`description` | 显示的名称和说明 |
| `default` | 默认值，必须符合本项的其他限制 |
| `enum` | 只能从这些值里选，显示为下拉框 |
| `minimum`、`maximum` | 数字范围 |
| `maxLength` | 文字最大长度 |
| `items: {"type": "string"}` | 列表里每一项的类型。文字列表按每行一项填写 |
| `format: "password"` | 密钥，页面上不显示原文 |
| `format: "textarea"` | 多行输入 |

不能留空的项写进和 `properties` 同级的 `required` 列表。

- 读取：`plugin.config["greeting"]`。结果是默认值加上用户保存的值，插件升级后新增的项会自动带上默认值。
- 保存：先按上表检查，不合格就不保存。通过后 `plugin.config` 立即换成新值，所以**每次用到时再读**，不要在启动时存一份。
- 密钥：名称以 `key`、`token`、`secret`、`password`、`cookie` 等结尾的文字项也按密钥处理。它们以明文存在本机的配置文件里。
- 启停由面板统一管理，新插件不需要自己加 `enable` 配置项。

## 5. 代码接口

入口模块可以定义以下内容，全部选填：

| 名称 | 什么时候调用 |
|---|---|
| `__commands__ = {"/hello": handler}` | 消息以该命令开头时调用 `await handler(event, args, plugin)` |
| `async def handle_event(event, plugin)` | 收到没有命中命令的事件 |
| `async def schedule(plugin)` | 插件加载后运行一次，循环要自己写。停用时会取消 |
| `def on_config_change(plugin)` | 控制台保存配置之后，可以是 `async` |
| `def on_unload(plugin)` | 停用、重载或退出时，可以是 `async`，最多等 5 秒。用来关闭连接、释放文件 |
| `__storage_name__` | 自定义存储文件名，默认是插件 id |

`plugin` 提供：

| 成员 | 说明 |
|---|---|
| `plugin.config` | 当前配置 |
| `await plugin.reply(event, text)` | 回到消息来源：群消息回群里，私聊回私聊 |
| `plugin.storage` | 长期存储：`get`、`set`、`delete`、`get_all`，写入后立即保存 |
| `plugin.session` | 按用户的临时数据，10 分钟不更新就过期：`get(user_id, key)`、`set(user_id, key, value)`、`clear_user(user_id)` |

约定：

- 命令先于 `handle_event`。命中后只运行这一个命令，消息不再交给其他插件或 AI。多个命令都能匹配时，长的优先。
- 在 `handle_event` 里调用 `event.cancel()`，后面的插件和 AI 就不会再处理这条消息。
- 用 `event.type.value.startswith("message")` 判断是不是消息。事件字段见 `core/event.py`。
- 导入模块时不要联网或做耗时的事。耗时的同步操作用 `await asyncio.to_thread(...)`，否则整个机器人都会卡住。
- 处理消息时抛出的异常会记到日志，不影响其他插件。

## 6. 状态与安装

| 状态 | 含义 |
|---|---|
| 运行中 | 已加载 |
| 已停用 | 不加载代码，重启后仍然停用；信息和配置照样能看能改 |
| 出错 | 清单不合格或加载失败，面板显示原因 |
| 未加载 | 运行期间新放进来的插件，重启后自动加载，或在配置页点「加载」 |

`agent_plugin` 是核心插件，不能停用或重载。

ZIP 的最外层放 `plugin.json`，或只放一个含 `plugin.json` 的文件夹。压缩包不超过 20 MB，解压后不超过 80 MB。安装不会覆盖同 id 的插件，装好后默认停用。更新时先删掉 `plugins/<id>` 文件夹再装，配置和存储会保留。

**安全**：插件和 MyBot 权限相同，没有沙箱，能读写本机文件、访问网络。只安装信得过的插件。

## 7. 控制台接口

都需要管理令牌，出错时返回 4xx。

| 接口 | 作用 |
|---|---|
| `GET /api/plugins` | 所有插件的信息、状态和配置 |
| `POST /api/plugins/{id}/enabled` | 启停，请求体 `{"enabled": true}` |
| `POST /api/plugins/{id}/reload` | 重新读取清单和代码 |
| `GET /api/plugins/{id}/config` | 读取配置、默认值和配置项定义 |
| `POST /api/plugins/{id}/config` | 保存配置，可以只提交改动的项 |
| `POST /api/plugins/upload` | 安装 ZIP，表单字段 `file` |
| `POST /api/plugins/scaffold` | 生成模板，请求体 `{"name": "my_plugin", "description": ""}` |

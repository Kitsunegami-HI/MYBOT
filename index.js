// index.js
const mineflayer = require('mineflayer');
const WebSocket = require('ws');
const { pathfinder, Movements, goals } = require('mineflayer-pathfinder');
const Vec3 = require('vec3');

// ===== 引入 prismarine-viewer（第一人称网页观看）=====
const { mineflayer: mineflayerViewer } = require('prismarine-viewer');

// ===== 配置 =====
const config = {
    host: process.env.MC_HOST || '127.0.0.1',
    port: parseInt(process.env.MC_PORT) || 25565,
    username: process.env.MC_USER || 'MyBot_AI',
    auth: process.env.MC_AUTH || 'offline'
};

// viewer 端口，默认 3000，可通过环境变量 VIEWER_PORT 修改
const viewerPort = parseInt(process.env.VIEWER_PORT) || 3000;

// ===== 连接 MyBot 的 WebSocket =====
const ws = new WebSocket('ws://127.0.0.1:8000/ws/minecraft');

// ===== 创建 Minecraft 机器人 =====
const bot = mineflayer.createBot({
    host: config.host,
    port: config.port,
    username: config.username,
    auth: config.auth
});

bot.loadPlugin(pathfinder);

// ===== 登录成功 =====
bot.on('login', () => {
    console.log(`✅ AI 玩家 ${config.username} 已登录！`);
    ws.send(JSON.stringify({ type: 'ready', message: '已进服' }));
});

// ===== 生成后启动 viewer（第一人称） =====
bot.once('spawn', () => {
    mineflayerViewer(bot, {
        port: viewerPort,
        firstPerson: true   // 第一人称视角
    });
    console.log(`🌐 查看器已启动: http://localhost:${viewerPort}`);
    console.log(`📺 在浏览器中打开上述地址即可观看 AI 的第一人称视角`);
});

// ===== 定期上报位置和附近玩家 =====
setInterval(() => {
    if (bot.entity) {
        ws.send(JSON.stringify({
            type: 'ai_position',
            position: [bot.entity.position.x, bot.entity.position.y, bot.entity.position.z],
            yaw: bot.entity.yaw,
            pitch: bot.entity.pitch
        }));
        const players = Object.values(bot.players).filter(p => p.username !== bot.username);
        ws.send(JSON.stringify({
            type: 'nearby_players',
            players: players.map(p => ({
                name: p.username,
                position: p.entity ? [p.entity.position.x, p.entity.position.y, p.entity.position.z] : null
            }))
        }));
    }
}, 2000);

// ===== 监听聊天 =====
bot.on('chat', (username, message) => {
    if (username === bot.username) return;
    ws.send(JSON.stringify({ type: 'chat', username, message }));
});

// ===== 玩家进出 =====
bot.on('playerJoined', (player) => {
    ws.send(JSON.stringify({ type: 'player_joined', username: player.username }));
});

bot.on('playerLeft', (player) => {
    ws.send(JSON.stringify({ type: 'player_left', username: player.username }));
});

// ===== 定期上报健康/饥饿/物品 =====
setInterval(() => {
    if (bot.player) {
        ws.send(JSON.stringify({
            type: 'health_update',
            health: bot.player.health,
            food: bot.player.food
        }));
        ws.send(JSON.stringify({
            type: 'inventory_update',
            inventory: bot.inventory.items().map(i => ({ name: i.name, count: i.count })),
            equipment: {
                mainhand: bot.inventory.slots[bot.inventory.selectedSlot]?.name || 'empty'
            }
        }));
    }
}, 5000);

// ===== 处理来自 Python 的指令 =====
ws.on('message', async (data) => {
    const payload = JSON.parse(data);
    try {
        switch (payload.type) {
            case 'send_chat':
                bot.chat(payload.message);
                break;
            case 'send_command':
                bot.chat('/' + payload.command);
                break;
            case 'move_to':
                const { x, y, z } = payload;
                const goal = new goals.GoalBlock(Math.floor(x), Math.floor(y), Math.floor(z));
                bot.pathfinder.setMovements(new Movements(bot));
                bot.pathfinder.setGoal(goal);
                break;
            case 'break_block':
                const block = bot.blockAt(new Vec3(payload.x, payload.y, payload.z));
                if (block) {
                    await bot.dig(block);
                    ws.send(JSON.stringify({ type: 'action_result', success: true, action: 'break_block' }));
                } else {
                    ws.send(JSON.stringify({ type: 'action_result', success: false, reason: '方块不存在' }));
                }
                break;
            case 'place_block':
                const blockType = payload.block;
                const item = bot.inventory.items().find(i => i.name === blockType);
                if (!item) {
                    ws.send(JSON.stringify({ type: 'action_result', success: false, reason: '背包中没有该方块' }));
                    break;
                }
                await bot.equip(item, 'hand');
                const refBlock = bot.blockAt(new Vec3(payload.x, payload.y, payload.z));
                if (!refBlock) {
                    ws.send(JSON.stringify({ type: 'action_result', success: false, reason: '目标位置不可放置' }));
                    break;
                }
                const face = new Vec3(0, 1, 0);
                await bot.placeBlock(refBlock, face);
                ws.send(JSON.stringify({ type: 'action_result', success: true, action: 'place_block' }));
                break;
            case 'equip_item':
                const targetItem = bot.inventory.items().find(i => i.name === payload.item);
                if (targetItem) {
                    await bot.equip(targetItem, 'hand');
                    ws.send(JSON.stringify({ type: 'action_result', success: true, action: 'equip_item' }));
                } else {
                    ws.send(JSON.stringify({ type: 'action_result', success: false, reason: '未找到物品' }));
                }
                break;
            default:
                console.log('未知指令:', payload.type);
        }
    } catch (err) {
        console.error('执行动作失败:', err);
        ws.send(JSON.stringify({ type: 'action_error', error: err.message }));
    }
});

// ===== 错误处理 =====
bot.on('error', (err) => console.log('❌ 机器人报错:', err));
ws.on('close', () => console.log('⚠️ 与 Python 的连接断开，重试中...'));
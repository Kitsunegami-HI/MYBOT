const mineflayer = require('mineflayer');
const WebSocket = require('ws');

// 从命令行或环境变量读取连接信息
const config = {
    host: process.env.MC_HOST || '127.0.0.1',    // 联机服务器IP
    port: parseInt(process.env.MC_PORT) || 25565,
    username: process.env.MC_USER || 'MyBot_AI', // 机器人名字
    // 如果是离线服务器，用 'offline'；如果是正版服务器，用 'microsoft'
    auth: process.env.MC_AUTH || 'offline'       
};

// 连接到 Python MyBot 的 WebSocket 服务（就是您现有的 8000 端口）
const ws = new WebSocket('ws://127.0.0.1:8000/ws/minecraft');

// 创建 Minecraft 机器人
const bot = mineflayer.createBot({
    host: config.host,
    port: config.port,
    username: config.username,
    auth: config.auth
});

bot.on('login', () => {
    console.log(`✅ AI 玩家 ${config.username} 已登录联机服务器！`);
    ws.send(JSON.stringify({ type: 'ready', message: '已进服' }));
});

// 监听游戏内聊天（包括其他玩家发的）
bot.on('chat', (username, message) => {
    // 忽略自己发的消息，防止死循环
    if (username === bot.username) return;
    
    console.log(`[游戏聊天] ${username}: ${message}`);
    // 转发给 Python AI 处理
    ws.send(JSON.stringify({
        type: 'chat',
        username: username,
        message: message
    }));
});

// 监听 WebSocket 指令（来自 Python AI 的回复）
ws.on('message', (data) => {
    const payload = JSON.parse(data);
    
    if (payload.type === 'send_chat') {
        // AI 要在公屏说话
        bot.chat(payload.message);
    } 
    else if (payload.type === 'send_command') {
        // AI 执行游戏指令（如 /tp、/give）
        bot.chat('/' + payload.command);
    }
    else if (payload.type === 'move_to') {
        // 高级操作：移动到指定坐标（需要配合 pathfinder 插件）
        const { x, y, z } = payload;
        // 简单示例：直接使用指令传送（需权限）
        bot.chat(`/tp ${bot.username} ${x} ${y} ${z}`);
    }
});

// 错误重连
bot.on('error', (err) => console.log('❌ 机器人报错:', err));
ws.on('close', () => console.log('⚠️ 与 Python 的连接断开，重试中...'));
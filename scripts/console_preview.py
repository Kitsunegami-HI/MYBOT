"""
新版控制台预览截图：起一个本地静态服务（不带后端，/api/* 全部 404，正好看降级效果），
用无头 Chromium 截陪伴模式 / 工作模式整页图，并顺带检查 8 个工作面板有没有横向溢出。

用法（在仓库根目录）：
    python scripts/console_preview.py                # 输出到 docs/console-preview/
    python scripts/console_preview.py . out mock     # 用内置假数据填满各面板，检查有数据时的版式
需要：pip install playwright && python -m playwright install chromium
"""
import sys, json, time, subprocess, os
from playwright.sync_api import sync_playwright
args = sys.argv[1:] + [None] * 3
root, out = args[0] or '.', args[1] or 'docs/console-preview'
mock = args[2] == 'mock'
os.makedirs(out, exist_ok=True)
srv = subprocess.Popen([sys.executable, '-m', 'http.server', '8765', '-d', root], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1)
MOCK = {
 '/api/status': {"system":{"running":True,"uptime_seconds":15342,"python_version":"3.11.9"},"adapters":[{"name":"onebot","running":True},{"name":"bilibili_live","running":True},{"name":"minecraft","running":False}],"plugins":[{"name":"agent_plugin"},{"name":"weather"},{"name":"reminder"}],"stats":{"total_messages":1284},"tokens":{"total":482113}},
 '/api/performance': {"cpu":23.5,"memory":91.2,"disk":64.0,"process_memory":312.4},
 '/api/stats': {"total_messages":1284,"tool_calls":97,"start_time":"2026-12-02T09:12:33","daily_messages":{"2026-11-28":40,"2026-11-30":120,"2026-12-01":88,"2026-12-02":31}},
 '/api/config': {"main_ai":{"provider":"deepseek","model":"deepseek-chat","api_key":"********","temperature":0.7,"system_prompt":"你是琴葉，一个温柔但做事利落的助手。"},"live2d":{"enabled":False,"model_path":"","scale":1.0},"bilibili_live":{"room_id":123456,"cookie":"********","admin_users":[1,2]}},
 '/api/plugins': [{"id":"weather","display_name":"天气提醒","version":"1.0.0","description":"每天早上发送天气。","author":"MyBot","homepage":"","license":"MIT","kind":"package","priority":100,"status":"running","enabled":True,"protected":False,"error":"","commands":[{"name":"/weather","description":"查天气"}],"has_event_handler":False,"has_schedule":True,"requirements":[],"config_schema":{"properties":{"city":{"type":"string","title":"默认城市"},"push":{"type":"boolean","title":"每天推送"}}},"config":{"city":"上海","push":True},"config_defaults":{"city":"北京","push":False}}],
 '/api/skills': {"enabled":True,"skills":[{"name":"fact-check","description":"核实一个说法是真是假","content":"1. 用 web_search 搜索。","enabled":True,"tools":[{"name":"web_search","title":"联网搜索","enabled":True}]}]},
 '/api/tools': {"mode":"auto","tools":[{"name":"web_search","title":"联网搜索","group":"联网与查询","description":"在互联网上搜索信息","enabled":True,"admin_only":False,"in_chat":True,"note":"ddgs","parameters":[{"name":"query","type":"string","description":"搜索关键词","enum":[],"required":True}]}]},
 '/api/knowledge': [{"title":"控制台使用说明","content":"陪伴模式聊天，工作模式管理。","tags":["帮助","控制台"],"file":"a.json"},{"title":"直播规则","content":"不回复广告弹幕。","tags":["直播"],"file":"b.json"}],
 '/api/live/status': {"status":"sis","viewers":328,"likes":5120,"history":[{"user":"观众A","msg":"晚上好！"},{"user":"观众B","msg":"今天播什么？"}]},
 '/api/minecraft/status': {"connected":True,"position":[128.4,64,-233.9],"health":18,"food":20,"game_mode":"survival","nearby_players":[{"name":"Steve"}]},
 '/api/minecraft/config': {"enabled":True,"host":"127.0.0.1","port":25565,"username":"MyBot_AI","auth":"offline"},
 '/api/minecraft/packs': [{"name":"modpack_v1.2.zip","size":53477376,"modified":"2026-11-30T10:00:00"}],
 '/api/logs': [{"role":"user","content":"今天天气怎么样？"},{"role":"bot","content":"上海今天多云，最高 12 度，出门记得加件外套。"}],
}
errors = []
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={'width': 1600, 'height': 960}, device_scale_factor=1)
    pg.on('pageerror', lambda e: errors.append('pageerror: %s' % e))
    pg.on('console', lambda m: m.type == 'error' and errors.append('console: ' + m.text))
    if mock:
        pg.route('**/api/**', lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps(MOCK.get(r.request.url.split('8765')[1].split('?')[0], {"status":"ok"}))))
    pg.goto('http://127.0.0.1:8765/static/console/index.html')
    pg.evaluate("localStorage.clear()"); pg.reload(); pg.wait_for_timeout(1500)
    pg.screenshot(path=f'{out}/companion.png', full_page=True)
    pg.click('.mode-btn[data-to="work"]'); pg.wait_for_timeout(1200)
    names = ['overview','stats','config','plugins','knowledge','live','game','logs']
    for n in names:
        pg.click(f'#workNav button[data-panel="{n}"]'); pg.wait_for_timeout(700)
        if n == 'config': pg.evaluate("document.querySelectorAll('.cfg-group').forEach(g=>g.classList.add('open'))")
        if n in ('plugins','knowledge'): pg.evaluate("document.querySelectorAll('details.item').forEach(d=>d.open=true)")
        pg.wait_for_timeout(250)
        # 溢出检查：面板内元素超出工作区右边界
        ov = pg.evaluate("""()=>{const body=document.querySelector('.work-body').getBoundingClientRect();const r=[];
          document.querySelectorAll('.panel.active *').forEach(e=>{const b=e.getBoundingClientRect();if(b.width&&b.right>body.right+1)r.push(e.className||e.tagName)});
          document.querySelectorAll('.panel.active .tile .v').forEach(e=>{if(e.scrollWidth>e.clientWidth+1)r.push('clip:'+e.textContent)});return r.slice(0,5)}""")
        if ov: errors.append(f'overflow {n}: {ov}')
        if mock: pg.screenshot(path=f'{out}/work-{n}.png', full_page=True)
    pg.click('#workNav button[data-panel="overview"]'); pg.wait_for_timeout(800)
    pg.screenshot(path=f'{out}/work.png', full_page=True)
    b.close()
srv.terminate()
print('\n'.join(errors) or 'no errors')

import websocket
paths = ["", "/ws", "/websocket"]
for path in paths:
    try:
        ws = websocket.create_connection(f"ws://127.0.0.1:19052{path}", timeout=2)
        print(f"✅ 路径 '{path}' 连接成功")
        ws.close()
        break
    except Exception as e:
        print(f"❌ 路径 '{path}' 失败: {e}")
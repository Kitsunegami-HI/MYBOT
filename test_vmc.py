# test_osc.py
from pythonosc import udp_client
import time

client = udp_client.SimpleUDPClient("127.0.0.1", 39539)

print("发送表情 Joy...")
client.send_message("/VMC/Ext/Blend/Val", ["Joy", 1.0])
client.send_message("/VMC/Ext/Blend/Apply", [])
time.sleep(2)

print("发送表情 Angry...")
client.send_message("/VMC/Ext/Blend/Val", ["Angry", 1.0])
client.send_message("/VMC/Ext/Blend/Apply", [])
time.sleep(2)

print("发送表情 Neutral...")
client.send_message("/VMC/Ext/Blend/Val", ["Neutral", 1.0])
client.send_message("/VMC/Ext/Blend/Apply", [])
print("完成")
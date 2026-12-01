import paho.mqtt.client as mqtt, time

msgs = {}
def on_m(c, u, m):
    msgs[m.topic] = m.payload.decode()

c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
c.on_message = on_m
c.connect("localhost", 1883, 10)
c.subscribe("$SYS/#")
c.loop_start()
time.sleep(3.0)
c.loop_stop()
c.disconnect()

for k in sorted(msgs.keys()):
    if any(x in k for x in ["message", "drop", "store", "publish", "received", "sent"]):
        print(f"{k}: {msgs[k]}")

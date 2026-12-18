import json

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion

BROKER_HOST = "127.0.0.1"
BROKER_PORT = 1883
TOPIC = "factory/line1/+"  # subscribe to all machines on line1
message_counts = {"M1": 0, "M2": 0, "M3": 0}
def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code.is_failure:
        print(f"Failed to connect: {reason_code}. Retrying...")
    else:
        client.subscribe(TOPIC)

def on_message(client, userdata, message):
    try:
        payload_str = message.payload.decode("utf-8")
        msg_dict = json.loads(payload_str)
        machine_name = msg_dict.get("machine")
        if machine_name in message_counts:
            message_counts[machine_name] += 1
    except (UnicodeDecodeError, json.JSONDecodeError) as err:
        print(f"WARNING: invalid message on {message.topic}: {message.payload!r} ({err})")
        return
    #print(f"{message.topic}: {msg_dict}")
    print(f"Message counts: {message_counts}")

mqttc = mqtt.Client(CallbackAPIVersion.VERSION2)
mqttc.on_connect = on_connect
mqttc.on_message = on_message

mqttc.connect(BROKER_HOST, BROKER_PORT)
mqttc.loop_forever()
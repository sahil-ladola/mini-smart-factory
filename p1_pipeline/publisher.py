import json

def publish_message(client, message):

    machine_name = message["machine"]
    message = json.dumps(message)
    topic = f"factory/line1/{machine_name}"

    info = client.publish(topic,message)
    info.wait_for_publish()
    
    return info

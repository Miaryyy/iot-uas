import network
import time
import json
from machine import Pin, ADC, time_pulse_us
from umqtt.simple import MQTTClient


URL = "https://raw.githubusercontent.com/Miaryyy/iot-uas/main/app.py"

WIFI_SSID = "Miaryyy"
WIFI_PASSWORD = "sweetbutter"


MQTT_BROKER = "broker.emqx.io"
MQTT_PORT = 1883


GROUP = "2420304011"


CLIENT_ID = "trjt-uas-" + GROUP + "-p1"


TOPIC_DATA = (
    "trjt/uas/" + GROUP + "/telemetry"
).encode()


TOPIC_PUMP = (
    "trjt/uas/" + GROUP + "/pompa"
).encode()


soil = ADC(Pin(34))
soil.atten(ADC.ATTN_11DB)


trig = Pin(22, Pin.OUT)
echo = Pin(23, Pin.IN)


led = Pin(19, Pin.OUT)


relay = Pin(26, Pin.OUT)


RELAY_ON = 0
RELAY_OFF = 1


SOIL_DRY = 3200
SOIL_WET = 1400


pump_state = False
manual_until = 0
manual_active = False


VERSION = "1.0.0"


led_mode = "normal"
led_state = 0
led_next = time.ticks_ms()
led_count = 0


def read_moisture():


    raw = soil.read()


    moisture = (
        (SOIL_DRY - raw) * 100
        / (SOIL_DRY - SOIL_WET)
    )


    moisture = max(0, min(100, moisture))


    return round(moisture, 1)


def read_distance():


    trig.value(0)
    time.sleep_us(2)


    trig.value(1)
    time.sleep_us(10)


    trig.value(0)


    duration = time_pulse_us(
        echo, 1, 30000
    )




    if duration < 0:
        return None


    distance = duration * 0.0343 / 2


    return round(distance, 1)


def read_height(distance):




    if distance is None:
        return None


    height = 50 - distance


    height = max(0, min(50, height))


    return round(height, 1)


def get_threshold(height):




    if height is None:
        return None, None




    if height < 10:
        return 65, 75




    elif height < 20:
        return 55, 65




    elif height < 30:
        return 45, 55




    else:
        return 40, 50


def set_pump(state):




    global pump_state




    pump_state = state




    if state:
        relay.value(RELAY_ON)
    else:
        relay.value(RELAY_OFF)


def automatic_pump(moisture, on, off):




    if moisture < on:
        set_pump(True)




    elif moisture >= off:
        set_pump(False)


def update_led(wifi_connected):


    global led_mode
    global led_state
    global led_next
    global led_count


    now = time.ticks_ms()


    if manual_active:
        led.value(1)
        led_mode = "manual"
        return


    if led_mode == "manual":
        led_mode = "normal"
        led_next = now


    if led_mode == "mqtt":


        if time.ticks_diff(now, led_next) >= 0:




            led_state = 1 - led_state
            led.value(led_state)




            led_count += 1




            led_next = time.ticks_add(
                led_next, 250
            )




            if led_count >= 8:




                led_mode = "normal"
                led_state = 0
                led.value(0)




        return




    # Startup dan normal
    interval = 1000 if wifi_connected else 200




    if time.ticks_diff(now, led_next) >= 0:




        led_state = 1 - led_state
        led.value(led_state)




        led_next = time.ticks_add(
            now, interval
        )








def start_mqtt_blink():




    global led_mode
    global led_state
    global led_next
    global led_count




    if manual_active:
        return




    led_mode = "mqtt"
    led_state = 1
    led_count = 0




    led.value(1)




    led_next = time.ticks_add(
        time.ticks_ms(), 250
    )


def connect_wifi():




    wifi = network.WLAN(network.STA_IF)




    wifi.active(True)




    wifi.connect(
        WIFI_SSID,
        WIFI_PASSWORD
    )




    print("Connecting WiFi...")


    while not wifi.isconnected():
        update_led(False)
        time.sleep_ms(50)


    print("WiFi connected!")
    print("IP:", wifi.ifconfig()[0])




    return wifi


def mqtt_callback(topic, message):




    global manual_until
    global manual_active


    command = message.decode().upper()


    print("MQTT Command:", command)


    if topic == TOPIC_PUMP:


        if command == "ON":


            manual_active = True




            manual_until = time.ticks_add(
                time.ticks_ms(), 10000
            )




            set_pump(True)




            print("Manual pump ON - 10 seconds")




        elif command == "OFF":




            manual_active = False
            manual_until = 0




            set_pump(False)




            print("Manual pump OFF")


def connect_mqtt():




    client = MQTTClient(
        CLIENT_ID,
        MQTT_BROKER,
        port=MQTT_PORT
    )




    client.set_callback(mqtt_callback)




    client.connect()




    client.subscribe(TOPIC_PUMP)




    print("MQTT connected!")




    return client


def main():




    global manual_active
    global manual_until




    print("SMART PLANT WATERING SYSTEM")
    print("Version:", VERSION)


    set_pump(False)


    wifi = connect_wifi()


    client = connect_mqtt()


    last_publish = time.ticks_ms()


    while True:
        try:  
            client.check_msg()
            now = time.ticks_ms()
            
            if manual_active:




                if time.ticks_diff(
                    now, manual_until
                ) >= 0:




                    manual_active = False
                    manual_until = 0




                    set_pump(False)




                    print("Manual pump timeout")


            if time.ticks_diff(
                now, last_publish
            ) >= 3000:




                moisture = read_moisture()




                distance = read_distance()




                height = read_height(distance)




                threshold_on, threshold_off = (
                    get_threshold(height)
                )


                if not manual_active:




                    if height is not None:


                        automatic_pump(
                            moisture,
                            threshold_on,
                            threshold_off
                        )




                if height is None:
                    stage = "Unknown"




                elif height < 10:
                    stage = "Semai"




                elif height < 20:
                    stage = "10-20 cm"




                elif height < 30:
                    stage = "20-30 cm"




                else:
                    stage = "Dewasa"




                # Data telemetry
                data = {




                    "nim": GROUP,




                    "version": VERSION,




                    "moisture": moisture,




                    "distance": distance,




                    "height": height,




                    "stage": stage,




                    "pump": pump_state,




                    "threshold_on": threshold_on,




                    "threshold_off": threshold_off




                }




                message = json.dumps(data)




                client.publish(
                    TOPIC_DATA,
                    message.encode(),
                    qos=0
                )




                print("Publish:", TOPIC_DATA.decode())
                print("Payload:", message)
                print()




                start_mqtt_blink()




                last_publish = time.ticks_ms()




            
            update_led(wifi.isconnected())




            time.sleep_ms(50)




        except Exception as e:




            print("Error:", e)




            try:
                client.disconnect()
            except:
                pass




            time.sleep(3)
            wifi = connect_wifi()
            client = connect_mqtt()


main()

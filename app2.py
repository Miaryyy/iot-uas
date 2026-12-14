import network
import time
import machine
import json


from machine import Pin, ADC, PWM
from umqtt.simple import MQTTClient


# =================================
# IDENTITAS
# =================================


NIM = "2420304011"
DEVICE_ID = "esp32-" + NIM


# =================================
# WIFI
# =================================


WIFI_SSID = "Miaryyy"
WIFI_PASSWORD = "sweetbutter"


# =================================
# MQTT
# =================================


MQTT_BROKER = "broker.emqx.io"
MQTT_PORT = 1883
MQTT_CLIENT_ID = "uas-" + NIM


TOPIC_TELEMETRY = b"trjt/uas/2420304011/telemetry"
TOPIC_COMMAND = b"trjt/uas/2420304011/pompa"


# =================================
# KONFIGURASI SENSOR
# =================================


soil = ADC(Pin(34))
soil.atten(ADC.ATTN_11DB)
soil.width(ADC.WIDTH_12BIT)


trig = Pin(22, Pin.OUT)
echo = Pin(23, Pin.IN)

led = Pin(19, Pin.OUT)


# =================================
# BUZZER
# =================================


buzzer = PWM(Pin(18))
buzzer.freq(2000)
buzzer.duty_u16(0)


BUZZER_VOLUME = 1500


# =================================
# KALIBRASI SOIL MOISTURE
# =================================


DRY_RAW = 3000
WET_RAW = 1300


# =================================
# VARIABEL SISTEM
# =================================


pump_status = False
remote_until = 0


mqtt = None
wifi = network.WLAN(network.STA_IF)


# =================================
# KONEKSI WIFI
# =================================


def connect_wifi():


    wifi.active(True)


    if wifi.isconnected():
        print("WiFi sudah terhubung")
        return


    print("Menghubungkan WiFi...")


    try:
        wifi.disconnect()
    except:
        pass


    time.sleep(5)


    wifi.connect(WIFI_SSID, WIFI_PASSWORD)


    timeout = 20


    while not wifi.isconnected() and timeout > 0:
        print("Menunggu WiFi...")
        time.sleep(5)
        timeout -= 1


    if wifi.isconnected():
        print("WiFi berhasil terhubung")
        print("IP:", wifi.ifconfig())
    else:
        raise Exception("WiFi gagal terhubung")


# =================================
# MEMBACA KELEMBAPAN TANAH
# =================================


def read_soil():


    raw = soil.read()


    moisture = (
        (DRY_RAW - raw) /
        (DRY_RAW - WET_RAW)
    ) * 100


    moisture = max(0, min(100, moisture))


    return raw, round(moisture, 1)


# =================================
# MEMBACA HC-SR04
# =================================


def read_distance():


    trig.off()
    time.sleep_us(2)


    trig.on()
    time.sleep_us(10)
    trig.off()


    duration = machine.time_pulse_us(
        echo, 1, 30000
    )


    if duration < 0:
        return None


    distance = (duration * 0.0343) / 2


    return round(distance, 1)


# =================================
# MENGHITUNG TINGGI TANAMAN
# =================================


def read_plant_height():


    distance = read_distance()


    if distance is None:
        return None


    height = 50 - distance


    height = max(0, min(50, height))


    return round(height, 1)


# =================================
# THRESHOLD KELEMBAPAN
# =================================


def get_threshold(height):


    if height < 10:
        return 65, 75


    elif height < 20:
        return 55, 65


    elif height < 30:
        return 45, 55


    else:
        return 40, 50


# =================================
# KONTROL BUZZER / SIMULASI POMPA
# =================================


def set_pump(status):


    global pump_status


    pump_status = status


    if status:
        buzzer.duty_u16(BUZZER_VOLUME)
        led.value(1)
    else:
        buzzer.duty_u16(0)
        led.value(0)


    print(
        "Status pompa:",
        "ON" if status else "OFF"
    )


# =================================
# PERINTAH MQTT
# =================================


def mqtt_callback(topic, msg):


    global remote_until


    command = msg.decode().strip().upper()


    print("Perintah Node-RED:", command)


    if command == "ON":


        remote_until = time.ticks_add(
            time.ticks_ms(), 10000
        )


        set_pump(True)


    elif command == "OFF":


        remote_until = 0
        set_pump(False)


# =================================
# KONEKSI MQTT
# =================================


def connect_mqtt():


    global mqtt


    mqtt = MQTTClient(
        MQTT_CLIENT_ID,
        MQTT_BROKER,
        port=MQTT_PORT,
        keepalive=60
    )


    mqtt.set_callback(mqtt_callback)
    mqtt.connect()
    mqtt.subscribe(TOPIC_COMMAND)


    print("MQTT berhasil terhubung")
    print("Menunggu perintah Node-RED")


# =================================
# MENGIRIM DATA TELEMETRI
# =================================


def send_telemetry(height, moisture, threshold_on, threshold_off):


    data = {
        "device_id": DEVICE_ID,
        "nim": NIM,
        "plant_height_cm": height,
        "soil_moisture_pct": moisture,
        "pump_status": "ON" if pump_status else "OFF",
        "threshold": {
            "on": threshold_on,
            "off": threshold_off
        },
        "uptime_ms": time.ticks_ms()
    }


    payload = json.dumps(data)


    mqtt.publish(
        TOPIC_TELEMETRY,
        payload.encode()
    )


    print("Data terkirim:", payload)


# =================================
# PROGRAM UTAMA
# =================================


connect_wifi()


while True:


    try:


        if not wifi.isconnected():
            connect_wifi()


        if mqtt is None:
            connect_mqtt()


        mqtt.check_msg()


        # Membaca sensor
        raw, moisture = read_soil()
        height = read_plant_height()


        if height is None:
            print("Pembacaan HC-SR04 gagal")
            time.sleep(1)
            continue


        # Menentukan threshold
        threshold_on, threshold_off = get_threshold(height)


        # Memeriksa mode remote
        current_time = time.ticks_ms()


        if remote_until != 0:


            if time.ticks_diff(
                remote_until, current_time
            ) <= 0:


                remote_until = 0
                print("Mode remote selesai")


        # Kontrol otomatis dengan hysteresis
        if remote_until == 0:


            if not pump_status and moisture < threshold_on:
                set_pump(True)


            elif pump_status and moisture >= threshold_off:
                set_pump(False)


        # Menampilkan data
        print("========================")
        print("NIM:", NIM)
        print("Soil raw:", raw)
        print("Kelembapan:", moisture, "%")
        print("Tinggi tanaman:", height, "cm")
        print("Threshold ON:", threshold_on, "%")
        print("Threshold OFF:", threshold_off, "%")
        print("Status:", "ON" if pump_status else "OFF")


        # Mengirim data MQTT
        send_telemetry(
            height,
            moisture,
            threshold_on,
            threshold_off
        )


        time.sleep(3)


    except Exception as e:


        print("Terjadi kesalahan:", e)


        set_pump(False)


        try:
            if mqtt is not None:
                mqtt.disconnect()
        except:
            pass


        mqtt = None


        time.sleep(3)

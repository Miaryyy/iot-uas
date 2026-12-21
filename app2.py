import network
import time
import machine
import json
import urequests
import re
from machine import Pin, ADC
from umqtt.simple import MQTTClient

# ==========================================
# IDENTITAS & VERSI (OTA)
# ==========================================
NIM = "2420304011"
DEVICE_ID = "esp32-" + NIM
VERSION = "2.0.0" 
GITHUB_RAW_URL = "https://raw.githubusercontent.com/Miaryyy/iot-uas/main/app2.py"

# ==========================================
# KONFIGURASI WIFI & MQTT
# ==========================================
WIFI_SSID = "Wokwi-GUEST"
WIFI_PASSWORD = ""

MQTT_BROKER = "broker.emqx.io"
MQTT_PORT = 1883
MQTT_CLIENT_ID = f"esp32-uas-{NIM}-{time.ticks_ms()}"
TOPIC_TELEMETRY = f"trjt/uas/{NIM}/telemetry"
TOPIC_COMMAND = f"trjt/uas/{NIM}/command"

# ==========================================
# KONFIGURASI PIN & THRESHOLD
# ==========================================
PIN_TRIG = 5
PIN_ECHO = 18
PIN_SOIL = 34
PIN_PUMP = 26  # LED/Relay pompa

THRESHOLD_ON = 45   # Pompa nyala jika kelembapan < 40%
THRESHOLD_OFF = 75  # Pompa mati jika kelembapan >= 70%

trig = Pin(PIN_TRIG, Pin.OUT)
echo = Pin(PIN_ECHO, Pin.IN)
soil = ADC(Pin(PIN_SOIL))
soil.atten(ADC.ATTN_11DB)
pump = Pin(PIN_PUMP, Pin.OUT)

status_pompa = "OFF"
manual_mode = False

# ==========================================
# FUNGSI WIFI
# ==========================================
def connect_wifi():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        print("[WiFi] Menghubungkan ke WiFi...", end="")
        wlan.connect(WIFI_SSID, WIFI_PASSWORD)
        while not wlan.isconnected():
            print(".", end="")
            time.sleep(0.5)
    print("\n[WiFi] Terhubung! IP:", wlan.ifconfig()[0])

# ==========================================
# FUNGSI OTA VIA GITHUB
# ==========================================
def cek_ota_github(url_raw, versi_sekarang):
    try:
        print("[OTA] Mengecek pembaruan di GitHub...")
        res = urequests.get(url_raw)
        if res.status_code == 200:
            kode_baru = res.text
            res.close()
            
            match = re.search(r'VERSION\s*=\s*"([^"]+)"', kode_baru)
            if match:
                versi_github = match.group(1)
                print(f"[OTA] Versi lokal: {versi_sekarang} | Versi GitHub: {versi_github}")
                if versi_github != versi_sekarang:
                    print("[OTA] Versi baru ditemukan! Memperbarui main.py...")
                    with open("main.py", "w") as f:
                        f.write(kode_baru)
                    print("[OTA] Update berhasil! Restarting ESP32...")
                    time.sleep(1)
                    machine.reset()
                else:
                    print("[OTA] Sudah menggunakan versi terbaru.")
            else:
                print("[OTA] Tag VERSION tidak ditemukan di file GitHub.")
        else:
            print(f"[OTA] Gagal akses GitHub. Status: {res.status_code}")
            res.close()
    except Exception as e:
        print("[OTA] Error:", e)

# ==========================================
# FUNGSI BACA SENSOR
# ==========================================
def baca_tinggi_tanaman():
    try:
        trig.off()
        time.sleep_us(2)
        trig.on()
        time.sleep_us(10)
        trig.off()
        
        duration = machine.time_pulse_us(echo, 1, 30000)
        if duration < 0:
            return 0.0
        jarak_cm = (duration * 0.0343) / 2
        return round(jarak_cm, 2)
    except:
        return 0.0

def baca_kelembapan():
    raw = soil.read()  # 0 - 4095
    persen = int((raw / 4095) * 100)
    return max(0, min(100, persen))

# ==========================================
# CALLBACK PERINTAH MQTT
# ==========================================
def on_message(topic, msg):
    global status_pompa, manual_mode
    try:
        perintah = msg.decode().strip().upper()
        print(f"[MQTT RX] {topic.decode()}: {perintah}")
        
        if perintah == "ON":
            manual_mode = True
            pump.on()
            status_pompa = "ON"
        elif perintah == "OFF":
            manual_mode = True
            pump.off()
            status_pompa = "OFF"
        elif perintah == "AUTO":
            manual_mode = False
        elif perintah == "OTA":
            cek_ota_github(GITHUB_RAW_URL, VERSION)
    except Exception as e:
        print("[MQTT RX Error]:", e)

# ==========================================
# PROGRAM UTAMA
# ==========================================
connect_wifi()
cek_ota_github(GITHUB_RAW_URL, VERSION)  # Cek OTA saat pertama kali nyala

client = MQTTClient(MQTT_CLIENT_ID, MQTT_BROKER, port=MQTT_PORT)
client.set_callback(on_message)
client.connect()
client.subscribe(TOPIC_COMMAND)
print(f"[MQTT] Terhubung ke {MQTT_BROKER} | Subscribe: {TOPIC_COMMAND}")

last_send = 0
INTERVAL = 3000  # Kirim data setiap 3 detik

while True:
    try:
        client.check_msg()
        now = time.ticks_ms()
        
        if time.ticks_diff(now, last_send) >= INTERVAL:
            last_send = now
            
            tinggi = baca_tinggi_tanaman()
            kelembapan = baca_kelembapan()
            
            # Logika otomatis pompa jika tidak mode manual
            if not manual_mode:
                if kelembapan < THRESHOLD_ON:
                    pump.on()
                    status_pompa = "ON"
                elif kelembapan >= THRESHOLD_OFF:
                    pump.off()
                    status_pompa = "OFF"
            
            payload = {
                "nim": NIM,
                "version": VERSION,
                "tinggi_tanaman": tinggi,
                "kelembapan": kelembapan,
                "status_pompa": status_pompa,
                "threshold_on": THRESHOLD_ON,
                "threshold_off": THRESHOLD_OFF
            }
            
            data_json = json.dumps(payload)
            client.publish(TOPIC_TELEMETRY, data_json)
            print(f"[MQTT TX] {data_json}")
            
    except Exception as e:
        print("[Loop Error]:", e)
        time.sleep(2)
        try:
            client.connect()
            client.subscribe(TOPIC_COMMAND)
        except:
            pass

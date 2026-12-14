import network
import time
import machine
import os
import gc
import urequests

from machine import Pin, ADC

# =========================
# KONFIGURASI WIFI
# =========================

SSID = "Miaryyy"
PASSWORD = "sweetbutter"

URL = "https://raw.githubusercontent.com/Miaryyy/iot-uas/main/app.py"

CHECK_INTERVAL = 60000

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

# =========================
# LED
# =========================

led = Pin(19, Pin.OUT)
led.off()

# =========================
# SENSOR ULTRASONIK
# =========================

trig = Pin(22, Pin.OUT)
echo = Pin(23, Pin.IN)

# =========================
# SENSOR KELEMBAPAN TANAH
# =========================

soil = ADC(Pin(34))
soil.atten(ADC.ATTN_11DB)

KERING = 3500
BASAH = 1500

# =========================
# WIFI
# =========================

wifi = network.WLAN(network.STA_IF)
wifi.active(True)

def connect_wifi():

    if wifi.isconnected():
        return True

    try:
        wifi.connect(SSID, PASSWORD)

        for i in range(10):
            if wifi.isconnected():
                print("WiFi terhubung!")
                return True

            time.sleep(1)

    except Exception as e:
        print("WiFi error:", e)

    return False

# =========================
# SENSOR ULTRASONIK
# =========================

def baca_jarak():

    trig.off()
    time.sleep_us(2)

    trig.on()
    time.sleep_us(10)
    trig.off()

    try:
        durasi = machine.time_pulse_us(echo, 1, 30000)

        if durasi < 0:
            return None

        jarak = (durasi * 0.0343) / 2

        return round(jarak, 2)

    except Exception:
        return None

# =========================
# SENSOR KELEMBAPAN
# =========================

def baca_kelembapan():

    nilai = soil.read()

    persen = (KERING - nilai) * 100 / (KERING - BASAH)

    persen = max(0, min(100, persen))

    return nilai, round(persen, 1)

# =========================
# OTA UPDATE
# =========================

def file_exists(name):

    try:
        os.stat(name)
        return True

    except OSError:
        return False

def check_update():

    response = None
    gc.collect()

    try:
        print("Memeriksa GitHub...")

        response = urequests.get(URL)

        if response.status_code != 200:
            raise Exception("HTTP:", response.status_code)

        new_code = response.content

        if not new_code:
            raise Exception("File kosong")

        compile(new_code.decode("utf-8"), "app.py", "exec")

        response.close()
        response = None

        with open("app.tmp", "wb") as f:
            f.write(new_code)

        with open("app.py", "rb") as f:
            old_code = f.read()

        if old_code == new_code:
            os.remove("app.tmp")
            print("Tidak ada pembaruan.")
            return

        if file_exists("app.bak"):
            os.remove("app.bak")

        os.rename("app.py", "app.bak")

        try:
            os.rename("app.tmp", "app.py")

        except Exception:
            os.rename("app.bak", "app.py")
            raise

        print("Kode baru ditemukan!")
        print("ESP32 akan restart...")

        machine.reset()

    except Exception as e:
        print("Update gagal:", e)

        if file_exists("app.tmp"):
            os.remove("app.tmp")

    finally:
        if response:
            response.close()

        gc.collect()

# =========================
# PROGRAM UTAMA
# =========================

print("Sistem sensor dimulai!")

last_check = time.ticks_ms()
last_led = time.ticks_ms()

while True:

    # LED berkedip
    if time.ticks_diff(
        time.ticks_ms(), last_led
    ) >= 1000:

        led.value(not led.value())
        last_led = time.ticks_ms()

    # Membaca ultrasonik
    jarak = baca_jarak()

    # Membaca kelembapan tanah
    nilai, kelembapan = baca_kelembapan()

    print("\n===== DATA SENSOR =====")

    if jarak is not None:
        print("Jarak:", jarak, "cm")
        print("Kelembapan:", kelembapan, "%")
    else:
        print("Jarak: Gagal dibaca")
        print("Kelembapan:", kelembapan, "%")

    # Cek pembaruan setiap 60 detik
    if time.ticks_diff(
        time.ticks_ms(), last_check
    ) >= CHECK_INTERVAL:

        if connect_wifi():
            check_update()

        last_check = time.ticks_ms()

    time.sleep(2)

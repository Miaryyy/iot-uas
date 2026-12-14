import machine
import time
from machine import Pin, ADC

# Ultrasonik
trig = Pin(22, Pin.OUT)
echo = Pin(23, Pin.IN)

#LED
led = Pin(19, Pin.OUT)
# Sensor kelembapan tanah
soil = ADC(Pin(34))
soil.atten(ADC.ATTN_11DB)

# Kalibrasi sensor
KERING = 3500
BASAH = 1500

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

def baca_kelembapan():
    nilai = soil.read()

    persen = (KERING - nilai) * 100 / (KERING - BASAH)
    persen = max(0, min(100, persen))

    return nilai, round(persen, 1)

while True:
    jarak = baca_jarak()
    nilai, kelembapan = baca_kelembapan()

    print("===== DATA SENSOR =====")

    if jarak is not None:
        print("Jarak:", jarak, "cm")
    else:
        print("Jarak: Gagal dibaca")

    print("Nilai ADC:", nilai)
    print("Kelembapan:", kelembapan, "%")

    time.sleep(2)

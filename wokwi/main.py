# 溫網室環境監測與自動噴霧降溫系統
# Raspberry Pi Pico W / MicroPython
#
# 接腳：
#   DHT11/DHT22 DATA -> GP15
#   土壤濕度 AOUT     -> GP26 (ADC0)
#   OLED SDA / SCL    -> GP4 / GP5 (I2C0)
#   繼電器 IN         -> GP16（控制霧化器電源）

import time
import json
import network
import dht
import ssd1306
from machine import Pin, ADC, I2C

try:
    from umqtt.simple import MQTTClient
except ImportError:
    from umqtt_simple import MQTTClient   # Wokwi 沒有內建 umqtt 時改用專案內的檔案

# ================= 設定區（依實際情況修改） =================
WIFI_SSID = "Wokwi-GUEST"      # 實體板改成教室或手機熱點的 Wi-Fi
WIFI_PASS = ""

MQTT_BROKER = "broker.hivemq.com"
TOPIC_DATA = b"npust115/gh7f3a/data"   # 上傳感測資料
TOPIC_CMD = b"npust115/gh7f3a/cmd"     # Node-RED 下達 AUTO / ON / OFF

USE_DHT22 = True          # Wokwi 只有 DHT22；接實體 DHT11 時改成 False
RELAY_ACTIVE_LOW = False  # 若繼電器是「低電平觸發」改成 True

# 噴霧控制門檻（開、關門檻分開，避免在門檻附近反覆開關）
TEMP_ON = 30.0    # 溫度 >= 30°C 開始噴霧
TEMP_OFF = 28.0   # 溫度 <= 28°C 且濕度 >= HUM_OFF 才關閉
HUM_ON = 60.0     # 濕度 <= 60% 開始噴霧
HUM_OFF = 70.0

SOIL_ALERT = 30   # 土壤濕度 < 30% 發出澆水提醒

# 土壤濕度校正：實體感測器請量「插在乾土」與「插在水裡」的 raw 值填入
SOIL_RAW_DRY = 65535      # 實體電容式約 50000 上下
SOIL_RAW_WET = 0          # 實體電容式約 20000 上下

READ_SEC = 2      # 每 2 秒讀一次感測器
PUBLISH_SEC = 5   # 每 5 秒上傳一次
# ===========================================================

sensor = dht.DHT22(Pin(15)) if USE_DHT22 else dht.DHT11(Pin(15))
soil_adc = ADC(26)
relay = Pin(16, Pin.OUT)
i2c = I2C(0, sda=Pin(4), scl=Pin(5), freq=400000)
oled = ssd1306.SSD1306_I2C(128, 64, i2c)

mode = "AUTO"        # AUTO / ON / OFF
mist = False
reason = "BOOT"
soil_alert = False
client = None


def set_relay(on):
    relay.value((not on) if RELAY_ACTIVE_LOW else on)


def read_soil_percent():
    raw = soil_adc.read_u16()
    pct = (SOIL_RAW_DRY - raw) * 100 / (SOIL_RAW_DRY - SOIL_RAW_WET)
    return max(0, min(100, round(pct))), raw


def decide(t, h):
    """回傳 (是否噴霧, 原因代碼)"""
    if mode == "ON":
        return True, "MANUAL_ON"
    if mode == "OFF":
        return False, "MANUAL_OFF"
    if t is None:
        return False, "SENSOR_ERR"        # 讀不到溫濕度就先關閉，避免一直噴
    if not mist and (t >= TEMP_ON or h <= HUM_ON):
        return True, "HOT" if t >= TEMP_ON else "DRY_AIR"
    if mist and t <= TEMP_OFF and h >= HUM_OFF:
        return False, "NORMAL"
    return mist, reason                   # 在緩衝區間內，維持原狀


def on_cmd(topic, msg):
    global mode
    cmd = msg.decode().strip().upper()
    if cmd in ("AUTO", "ON", "OFF"):
        mode = cmd
        print("mode ->", mode)


def connect_wifi(timeout=30):
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        wlan.connect(WIFI_SSID, WIFI_PASS)
        start = time.time()
        while not wlan.isconnected() and time.time() - start < timeout:
            time.sleep(0.5)
    print("WiFi:", wlan.isconnected())
    return wlan.isconnected()


def connect_mqtt():
    global client
    if MQTTClient is None:
        return False
    try:
        cid = "pico-gh-" + str(time.ticks_ms())
        client = MQTTClient(cid, MQTT_BROKER, keepalive=60)
        client.set_callback(on_cmd)
        client.connect()
        client.subscribe(TOPIC_CMD)
        print("MQTT connected")
        return True
    except Exception as e:
        print("MQTT fail:", e)
        client = None
        return False


def publish(data):
    global client
    if client is None:
        return
    try:
        client.publish(TOPIC_DATA, json.dumps(data))
    except Exception as e:
        print("publish fail:", e)
        client = None


def show(t, h, soil):
    oled.fill(0)
    oled.text("Greenhouse IoT", 0, 0)
    if t is None:
        oled.text("DHT ERROR", 0, 14)
    else:
        oled.text("T:{:.1f}C H:{:.0f}%".format(t, h), 0, 14)
    oled.text("Soil:{}%".format(soil), 0, 26)
    oled.text("Mist:{} {}".format("ON" if mist else "OFF", mode), 0, 38)
    oled.text(reason, 0, 50)
    oled.show()


# ======================= 主程式 =======================
set_relay(False)
oled.text("Starting...", 0, 0)
oled.show()

if connect_wifi():
    connect_mqtt()

last_pub = 0
last_retry = time.time()

while True:
    # 1. 感測
    try:
        sensor.measure()
        t, h = sensor.temperature(), sensor.humidity()
    except OSError:
        t, h = None, None
    soil, soil_raw = read_soil_percent()

    # 2. 判斷 + 3. 控制
    new_mist, new_reason = decide(t, h)
    event = new_mist != mist
    mist, reason = new_mist, new_reason
    set_relay(mist)

    new_alert = soil < SOIL_ALERT
    alert_event = new_alert and not soil_alert   # 剛變乾的那一次才通知
    soil_alert = new_alert

    show(t, h, soil)

    # 4. 上傳與記錄（噴霧開關或土壤變乾時立即上傳）
    if client is not None:
        try:
            client.check_msg()
        except Exception:
            client = None

    now = time.time()
    if event or alert_event or now - last_pub >= PUBLISH_SEC:
        data = {
            "temp": t, "hum": h,
            "soil": soil, "soil_raw": soil_raw,
            "mist": mist, "mode": mode, "reason": reason,
            "soil_alert": soil_alert,
            "event": "MIST_ON" if (event and mist) else
                     "MIST_OFF" if event else
                     "SOIL_DRY" if alert_event else ""
        }
        print(data)
        publish(data)
        last_pub = now

    # 斷線時每 30 秒重連一次；斷線期間仍照常在本地控制
    if client is None and now - last_retry >= 30:
        last_retry = now
        if connect_wifi(20):
            connect_mqtt()

    time.sleep(READ_SEC)

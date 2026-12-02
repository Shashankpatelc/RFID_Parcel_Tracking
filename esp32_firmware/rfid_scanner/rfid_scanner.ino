/*
 * ===========================================================================
 *  RFID Parcel Tracking — ESP32 scanner node
 * ===========================================================================
 *
 *  Reads MIFARE tag UIDs with an MFRC522 reader and POSTs every read to the
 *  Flask backend:
 *
 *      POST <BACKEND_URL>
 *      {
 *        "tag_uid": "A3B4C5D6",
 *        "device_id": "ESP32-HUB-01",
 *        "location_code": "MYS-HUB",
 *        "rssi": -61
 *      }
 *
 *  The backend replies 201 on success, 404 when the tag is not registered to
 *  any parcel and 422 when the checkpoint code is unknown.
 *
 *  ---------------------------------------------------------------------------
 *  Wiring (MFRC522 -> ESP32 DevKit V1, VSPI bus)
 *  ---------------------------------------------------------------------------
 *      SDA/SS  -> GPIO 5          SCK  -> GPIO 18
 *      MOSI    -> GPIO 23         MISO -> GPIO 19
 *      RST     -> GPIO 22         3.3V -> 3V3     GND -> GND
 *      Green LED -> GPIO 25 (330 ohm series resistor)
 *      Red LED   -> GPIO 26 (330 ohm series resistor)
 *
 *  Required library: "MFRC522" by GithubCommunity (Arduino Library Manager)
 *  WiFi / HTTPClient ship with the ESP32 Arduino core.
 * ===========================================================================
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include <SPI.h>
#include <MFRC522.h>

// ---------------------------------------------------------------------------
// Configuration — edit these for your network and backend
// ---------------------------------------------------------------------------
const char* WIFI_SSID     = "YOUR_WIFI_SSID";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";

// Flask server base URL, e.g. "http://192.168.1.50:5000/api/scans"
const char* BACKEND_URL   = "http://192.168.1.50:5000/api/scans";

// How this scanner identifies itself and which checkpoint it guards.
const char* DEVICE_ID     = "ESP32-HUB-01";
const char* LOCATION_CODE = "MYS-HUB";

// Must match the backend's SCANNER_API_KEY (leave "" when unset).
const char* API_KEY       = "";

constexpr uint8_t  PIN_SS         = 5;    // MFRC522 SDA
constexpr uint8_t  PIN_RST        = 22;   // MFRC522 RST
constexpr uint8_t  PIN_LED_GREEN  = 25;
constexpr uint8_t  PIN_LED_RED    = 26;

constexpr uint32_t TAG_COOLDOWN_MS   = 4000;  // ignore re-reads of the same tag
constexpr uint8_t  HTTP_MAX_RETRIES  = 3;
constexpr uint32_t HTTP_RETRY_DELAY_MS = 1500;
constexpr uint32_t HTTP_TIMEOUT_MS   = 5000;

MFRC522 mfrc522(PIN_SS, PIN_RST);

String   lastUid    = "";
uint32_t lastSeenMs = 0;

// ---------------------------------------------------------------------------
// Setup / loop
// ---------------------------------------------------------------------------

void setup() {
  Serial.begin(115200);
  pinMode(PIN_LED_GREEN, OUTPUT);
  pinMode(PIN_LED_RED, OUTPUT);
  digitalWrite(PIN_LED_GREEN, LOW);
  digitalWrite(PIN_LED_RED, LOW);

  SPI.begin();                 // VSPI: SCK=18, MISO=19, MOSI=23
  mfrc522.PCD_Init();
  delay(4);
  Serial.println(F("\n[RFID] Parcel scanner booting"));
  Serial.println(F("[RFID] MFRC522 reader initialised"));

  ensureWiFi();
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) {
    ensureWiFi();
  }

  // Look for a new tag on the reader.
  if (!mfrc522.PICC_IsNewCardPresent() || !mfrc522.PICC_ReadCardSerial()) {
    return;
  }

  String uid = uidToString(mfrc522.uid.uidByte, mfrc522.uid.size);
  mfrc522.PICC_HaltA();
  mfrc522.PCD_StopCrypto1();

  // Debounce: a tag resting on the reader fires continuously.
  uint32_t now = millis();
  if (uid == lastUid && (now - lastSeenMs) < TAG_COOLDOWN_MS) {
    return;
  }
  lastUid = uid;
  lastSeenMs = now;

  Serial.printf("[RFID] Tag detected: %s\n", uid.c_str());

  if (sendScan(uid)) {
    blink(PIN_LED_GREEN, 2, 120);   // accepted
  } else {
    blink(PIN_LED_RED, 3, 150);     // rejected / network problem
  }
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

String uidToString(byte* buffer, byte length) {
  String out = "";
  for (byte i = 0; i < length; i++) {
    if (buffer[i] < 0x10) out += '0';
    out += String(buffer[i], HEX);
  }
  out.toUpperCase();
  return out;
}

bool sendScan(const String& uid) {
  if (WiFi.status() != WL_CONNECTED) {
    ensureWiFi();
  }
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println(F("[HTTP] WiFi unavailable — scan dropped"));
    return false;
  }

  // Hand-built JSON keeps the sketch free of extra dependencies.
  char body[256];
  snprintf(body, sizeof(body),
           "{\"tag_uid\":\"%s\",\"device_id\":\"%s\",\"location_code\":\"%s\",\"rssi\":%d}",
           uid.c_str(), DEVICE_ID, LOCATION_CODE, WiFi.RSSI());

  for (uint8_t attempt = 1; attempt <= HTTP_MAX_RETRIES; attempt++) {
    HTTPClient http;
    http.begin(BACKEND_URL);
    http.addHeader("Content-Type", "application/json");
    if (strlen(API_KEY) > 0) {
      http.addHeader("X-API-Key", API_KEY);
    }
    http.setTimeout(HTTP_TIMEOUT_MS);

    int code = http.POST(reinterpret_cast<uint8_t*>(body), strlen(body));
    String response = http.getString();
    http.end();

    if (code == 200 || code == 201) {
      Serial.printf("[HTTP] Scan accepted (HTTP %d)\n", code);
      return true;
    }

    Serial.printf("[HTTP] Scan rejected (HTTP %d): %s\n", code, response.c_str());
    if (code == 404 || code == 422) {
      return false;  // unknown tag/checkpoint — retrying will not help
    }
    delay(HTTP_RETRY_DELAY_MS * attempt);
  }
  return false;
}

void ensureWiFi() {
  if (WiFi.status() == WL_CONNECTED) {
    return;
  }
  Serial.printf("[WiFi] Connecting to %s", WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  uint32_t start = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - start < 15000) {
    delay(400);
    Serial.print('.');
  }

  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("\n[WiFi] Connected, IP %s (RSSI %d dBm)\n",
                  WiFi.localIP().toString().c_str(), WiFi.RSSI());
  } else {
    Serial.println(F("\n[WiFi] Connection failed — will retry"));
  }
}

void blink(uint8_t pin, uint8_t times, uint32_t delayMs) {
  for (uint8_t i = 0; i < times; i++) {
    digitalWrite(pin, HIGH);
    delay(delayMs);
    digitalWrite(pin, LOW);
    delay(delayMs);
  }
}

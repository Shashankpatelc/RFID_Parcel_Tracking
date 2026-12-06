/*
 * RFID Parcel Tracking - ESP32 + RC522 scanner
 * ==============================================
 *
 * One sketch for both phases:
 *
 *   PHASE 1 (hardware test):
 *     - Set ENABLE_WIFI to false (default below).
 *     - Upload, open Serial Monitor at 115200 baud, scan a card.
 *     - You should see the UID printed like:  UID: 04:A3:B2:C1
 *     - Copy that UID into the website when registering a parcel.
 *
 *   PHASE 4 (connect to Flask):
 *     - Set ENABLE_WIFI to true.
 *     - Fill in WIFI_SSID / WIFI_PASSWORD (your laptop's Wi-Fi network).
 *     - Set SERVER_URL to http://<your-laptop-IP>:5000/api/scan
 *       (find the laptop IP: `ipconfig` on Windows / `ip addr` on Linux).
 *     - ESP32 and laptop MUST be on the same Wi-Fi/LAN.
 *     - Upload again. Every scan is now POSTed to Flask and the server's
 *       reply (registered / duplicate / unknown) is printed to Serial.
 *
 * WIRING (ESP32 DevKit - default VSPI pins). RC522 is 3.3V ONLY - never 5V!
 *
 *   RC522 pin   ->  ESP32 pin
 *   ------------------------------------------------
 *   SDA (SS)    ->  GPIO 5
 *   SCK         ->  GPIO 18
 *   MOSI        ->  GPIO 23
 *   MISO        ->  GPIO 19
 *   RST         ->  GPIO 22
 *   VCC         ->  3V3        <-- 3.3V, NEVER 5V
 *   GND         ->  GND
 *   IRQ         ->  not connected
 *
 * If your board is not an ESP32 DevKit V1 (e.g. ESP32-S3, different pinout),
 * only the GPIO numbers above may need changing - check your board's
 * pinout diagram and edit SS_PIN / RST_PIN / SPI.begin(...) accordingly.
 *
 * Arduino IDE setup:
 *   - Board: "ESP32 Dev Board Module" (or your exact board)
 *   - Library: install "MFRC522" by GithubCommunity (Library Manager)
 *   - Wi-Fi / HTTPClient / SPI / ArduinoJson come built-in with ESP32 core.
 *     (This sketch builds the JSON by hand, so no extra library is needed.)
 */

#include <SPI.h>
#include <MFRC522.h>
#include <WiFi.h>
#include <HTTPClient.h>

// ---------------------------------------------------------------------------
// CONFIG - edit these
// ---------------------------------------------------------------------------

// Phase 1: false.  Phase 4: true.
const bool ENABLE_WIFI = false;

const char *WIFI_SSID = "YOUR_WIFI_NAME";
const char *WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";

// Flask server on your laptop. Use the laptop's LAN IP, NOT localhost.
const char *SERVER_URL = "http://192.168.1.100:5000/api/scan";

const char *CHECKPOINT_NAME = "Checkpoint-1";  // this reader's location
const char *DEVICE_ID = "ESP32-01";

// RC522 wiring (see header comment)
const int SS_PIN = 5;
const int RST_PIN = 22;

// ---------------------------------------------------------------------------

MFRC522 rfid(SS_PIN, RST_PIN);

void connectWiFi() {
  if (!ENABLE_WIFI) return;

  Serial.print("Connecting to Wi-Fi: ");
  Serial.println(WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  int tries = 0;
  while (WiFi.status() != WL_CONNECTED && tries < 40) {
    delay(500);
    Serial.print(".");
    tries++;
  }
  Serial.println();

  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("Wi-Fi connected. ESP32 IP: ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println("Wi-Fi FAILED. Check SSID/password. "
                   "UIDs will still print on Serial (Phase 1 mode).");
  }
}

// Format the scanned UID as uppercase hex with colons, e.g. "04:A3:B2:C1"
String uidToString() {
  String uid = "";
  for (byte i = 0; i < rfid.uid.size; i++) {
    if (i > 0) uid += ":";
    if (rfid.uid.uidByte[i] < 0x10) uid += "0";  // keep leading zero
    uid += String(rfid.uid.uidByte[i], HEX);
  }
  uid.toUpperCase();
  return uid;
}

// POST the UID to Flask and print the server's reply to Serial.
// Returns: 200 registered, 200 duplicate, 404 unknown tag, -1 on failure.
int sendUidToServer(const String &uid) {
  if (!ENABLE_WIFI) return -1;
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("Wi-Fi not connected - reconnecting...");
    connectWiFi();
    if (WiFi.status() != WL_CONNECTED) return -1;
  }

  HTTPClient http;
  http.begin(SERVER_URL);
  http.addHeader("Content-Type", "application/json");
  http.setTimeout(8000);

  String body = "{\"uid\":\"" + uid + "\","
                "\"checkpoint\":\"" + CHECKPOINT_NAME + "\"," +
                "\"device_id\":\"" + DEVICE_ID + "\"}";

  Serial.print("POST ");
  Serial.print(SERVER_URL);
  Serial.print("  body: ");
  Serial.println(body);

  int httpCode = http.POST(body);
  String payload = http.getString();
  http.end();

  Serial.print("HTTP ");
  Serial.print(httpCode);
  Serial.print("  response: ");
  Serial.println(payload);

  if (httpCode == 200) {
    if (payload.indexOf("\"duplicate\"") >= 0) {
      Serial.println(">> Duplicate scan (server ignored it).");
    } else {
      Serial.println(">> Parcel identified by server.");
    }
  } else if (httpCode == 404) {
    Serial.println(">> UNKNOWN TAG - not assigned to any parcel.");
  } else if (httpCode > 0) {
    Serial.println(">> Server replied with an error (see response above).");
  } else {
    Serial.println(">> Could not reach server. Is Flask running on the "
                   "laptop IP in SERVER_URL? Is the laptop firewall OK?");
  }
  return httpCode;
}

void setup() {
  Serial.begin(115200);
  delay(500);
  Serial.println();
  Serial.println("=== RFID Parcel Tracking - ESP32 scanner ===");
  Serial.println(ENABLE_WIFI ? "Mode: Wi-Fi + Flask server (Phase 4)"
                             : "Mode: Serial only (Phase 1 hardware test)");

  SPI.begin(18, 19, 23, SS_PIN);  // SCK, MISO, MOSI, SS (ESP32 VSPI defaults)
  rfid.PCD_Init();

  byte version = rfid.PCD_ReadRegister(rfid.VersionReg);
  Serial.print("MFRC522 firmware version: 0x");
  Serial.println(version, HEX);
  if (version == 0x00 || version == 0xFF) {
    Serial.println("WARNING: RC522 not responding. Check wiring "
                   "(3.3V! SDA->GPIO5, SCK->18, MOSI->23, MISO->19, RST->22).");
  } else {
    Serial.println("RC522 OK. Present a card/tag to the reader...");
  }

  connectWiFi();
}

void loop() {
  // If Wi-Fi drops later, reconnect quietly so the next scan works.
  if (ENABLE_WIFI && WiFi.status() != WL_CONNECTED) {
    connectWiFi();
  }

  // Wait for a new card
  if (!rfid.PICC_IsNewCardPresent()) return;
  if (!rfid.PICC_ReadCardSerial()) return;

  String uid = uidToString();
  Serial.println();
  Serial.print("Card detected. UID: ");
  Serial.println(uid);

  if (ENABLE_WIFI) {
    sendUidToServer(uid);
  } else {
    Serial.println("(Phase 1 mode: copy this UID into the website when "
                   "registering the parcel.)");
  }

  rfid.PICC_HaltA();
  rfid.PCD_StopCrypto1();

  delay(1000);  // brief pause so one held tag is not read many times;
                // the server also ignores repeats within a few seconds.
}

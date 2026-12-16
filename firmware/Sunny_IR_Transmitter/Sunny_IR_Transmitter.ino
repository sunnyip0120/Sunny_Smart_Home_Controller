#define IR_SEND_PIN 5
#include <IRremote.hpp>
#include <freertos/semphr.h>

#if __has_include("LanSecrets.h")
#include "LanSecrets.h"
#include <ESPmDNS.h>
#include <WiFi.h>
#include <esp_https_server.h>
extern "C" {
#include <mbedtls/constant_time.h>
}
#endif

struct LightAction {
    char serialKey;
    uint8_t command;
    const char *name;
    const char *label;
    const char *uri;
};

constexpr uint16_t LIGHT_ADDRESS = 0x80;
LightAction actions[] = {
    {'1', 0x01, "power_toggle", "Power ON/OFF", "/actions/power_toggle"},
    {'2', 0x05, "night_light", "Night Light", "/actions/night_light"},
    {'3', 0x06, "color_temp_cycle", "Color Temperature Cycle", "/actions/color_temp_cycle"},
};

StaticSemaphore_t irMutexStorage;
SemaphoreHandle_t irMutex;

bool sendAction(const LightAction &action, TickType_t wait);
bool sendAction(const LightAction &action, TickType_t wait) {
    if (xSemaphoreTake(irMutex, wait) != pdTRUE) {
        return false;
    }
    IrSender.sendNEC(LIGHT_ADDRESS, action.command, 0);
    xSemaphoreGive(irMutex);
    Serial.printf("[TX] %s\n", action.label);
    return true;
}

#if __has_include("LanSecrets.h")
constexpr uint16_t HTTPS_PORT = 8443;
constexpr unsigned long WIFI_RETRY_MS = 20000;
constexpr unsigned long SERVICE_RETRY_MS = 5000;

httpd_handle_t server = nullptr;
bool mdnsRunning = false;
IPAddress connectedAddress;
unsigned long lastWiFiRetry;
unsigned long lastServiceAttempt;

bool isAuthorized(httpd_req_t *request) {
    char supplied[sizeof(LAN_AUTHORIZATION)] = {};
    if (httpd_req_get_hdr_value_len(request, "Authorization") != sizeof(supplied) - 1) {
        return false;
    }
    return httpd_req_get_hdr_value_str(request, "Authorization", supplied, sizeof(supplied)) == ESP_OK
        && mbedtls_ct_memcmp(supplied, LAN_AUTHORIZATION, sizeof(supplied)) == 0;
}

esp_err_t replyJson(httpd_req_t *request, const char *status, const char *body) {
    httpd_resp_set_status(request, status);
    httpd_resp_set_type(request, "application/json");
    httpd_resp_set_hdr(request, "Cache-Control", "no-store");
    return httpd_resp_sendstr(request, body);
}

esp_err_t statusHandler(httpd_req_t *request) {
    if (!isAuthorized(request)) {
        return replyJson(request, "401 Unauthorized", R"({"ok":false,"error":"unauthorized"})");
    }
    return replyJson(request, "200 OK", R"({"ok":true,"controller":"sunny-ir","protocol":1})");
}

esp_err_t actionHandler(httpd_req_t *request) {
    if (!isAuthorized(request)) {
        const auto result = replyJson(request, "401 Unauthorized", R"({"ok":false,"error":"unauthorized"})");
        return request->content_len == 0 ? result : ESP_FAIL;
    }
    if (request->content_len != 0) {
        replyJson(request, "400 Bad Request", R"({"ok":false,"error":"unexpected_body"})");
        return ESP_FAIL;
    }

    const auto &action = *static_cast<const LightAction *>(request->user_ctx);
    if (!sendAction(action, 0)) {
        return replyJson(request, "503 Service Unavailable", R"({"ok":false,"error":"ir_busy"})");
    }

    char body[96];
    snprintf(body, sizeof(body), R"({"ok":true,"result":"ir_sent","action":"%s"})", action.name);
    return replyJson(request, "200 OK", body);
}

void startHttps() {
    httpd_ssl_config_t config = HTTPD_SSL_CONFIG_DEFAULT();
    config.port_secure = HTTPS_PORT;
    config.servercert = reinterpret_cast<const uint8_t *>(LAN_CERTIFICATE);
    config.servercert_len = sizeof(LAN_CERTIFICATE);
    config.prvtkey_pem = reinterpret_cast<const uint8_t *>(LAN_PRIVATE_KEY);
    config.prvtkey_len = sizeof(LAN_PRIVATE_KEY);
    config.tls_handshake_timeout_ms = 4000;
    config.httpd.stack_size = 10240;
    config.httpd.recv_wait_timeout = 3;
    config.httpd.send_wait_timeout = 3;
    config.httpd.lru_purge_enable = true;

    httpd_handle_t handle = nullptr;
    if (httpd_ssl_start(&handle, &config) != ESP_OK) {
        Serial.println("[HTTPS] Server start failed");
        return;
    }

    const httpd_uri_t status = {"/status", HTTP_GET, statusHandler, nullptr};
    esp_err_t result = httpd_register_uri_handler(handle, &status);
    for (auto &action : actions) {
        if (result != ESP_OK) {
            break;
        }
        const httpd_uri_t route = {action.uri, HTTP_POST, actionHandler, &action};
        result = httpd_register_uri_handler(handle, &route);
    }

    if (result != ESP_OK) {
        httpd_ssl_stop(handle);
        Serial.println("[HTTPS] Route registration failed");
        return;
    }
    server = handle;
    Serial.printf("[HTTPS] Listening on port %u\n", HTTPS_PORT);
}

void maintainLan() {
    const unsigned long now = millis();
    if (WiFi.status() != WL_CONNECTED) {
        if (connectedAddress != IPAddress()) {
            connectedAddress = IPAddress();
            if (mdnsRunning) {
                MDNS.end();
                mdnsRunning = false;
            }
            Serial.println("[Wi-Fi] Disconnected");
            lastWiFiRetry = now;
        }
        if (now - lastWiFiRetry >= WIFI_RETRY_MS) {
            lastWiFiRetry = now;
            WiFi.reconnect();
        }
        return;
    }

    const IPAddress address = WiFi.localIP();
    if (address != connectedAddress) {
        connectedAddress = address;
        if (mdnsRunning) {
            MDNS.end();
            mdnsRunning = false;
        }
        Serial.printf("[Wi-Fi] MAC %s\n", WiFi.macAddress().c_str());
        Serial.printf("[Wi-Fi] IP %s\n", address.toString().c_str());
        lastServiceAttempt = now - SERVICE_RETRY_MS;
    }
    if (now - lastServiceAttempt < SERVICE_RETRY_MS) {
        return;
    }
    lastServiceAttempt = now;
    if (!server) {
        startHttps();
    }
    if (server && !mdnsRunning) {
        mdnsRunning = MDNS.begin(LAN_HOST_LABEL);
        if (mdnsRunning) {
            Serial.printf("[mDNS] https://%s.local:%u\n", LAN_HOST_LABEL, HTTPS_PORT);
        }
    }
}
#endif

void setup() {
    Serial.begin(115200);
    IrSender.begin(IR_SEND_PIN);
    irMutex = xSemaphoreCreateMutexStatic(&irMutexStorage);

    Serial.println("Sunny IR Transmitter v0.4.1");
    for (const auto &action : actions) {
        Serial.printf("%c - %s\n", action.serialKey, action.label);
    }
#if __has_include("LanSecrets.h")
    WiFi.persistent(false);
    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(true);
    lastWiFiRetry = millis();
    WiFi.begin(LAN_WIFI_SSID, LAN_WIFI_PASSWORD);
#else
    Serial.println("[Wi-Fi] Serial only. Generate LanSecrets.h to enable HTTPS.");
#endif
}

void loop() {
    if (Serial.available() > 0) {
        const char input = Serial.read();
        if (input != '\r' && input != '\n') {
            bool handled = false;
            for (const auto &action : actions) {
                if (input == action.serialKey) {
                    sendAction(action, portMAX_DELAY);
                    handled = true;
                    break;
                }
            }
            if (!handled) {
                Serial.println("[ERROR] Invalid command");
            }
        }
    }
#if __has_include("LanSecrets.h")
    maintainLan();
#endif
    delay(1);
}

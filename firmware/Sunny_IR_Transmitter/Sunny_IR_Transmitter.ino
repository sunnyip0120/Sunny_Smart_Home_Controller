#define IR_SEND_PIN 5
#include <IRremote.hpp>

const uint16_t LIGHT_ADDRESS = 0x80;

void setup() {
    Serial.begin(115200);
    IrSender.begin(IR_SEND_PIN);

    Serial.println("================================");
    Serial.println("Sunny IR Transmitter v0.3");
    Serial.println("ESP32-S3-N16R8");
    Serial.println("Transmitter GPIO: 5");
    Serial.println("Status: READY");
    Serial.println("================================");
    Serial.println("1 - Power ON/OFF");
    Serial.println("2 - Night Light");
    Serial.println("3 - Color Temperature Cycle");
    Serial.println("================================");
}

void loop() {
    if (Serial.available() > 0) {
        char input = Serial.read();

        switch (input) {
            case '1':
                IrSender.sendNEC(LIGHT_ADDRESS, 0x01, 0);
                Serial.println("[TX] Power ON/OFF");
                break;

            case '2':
                IrSender.sendNEC(LIGHT_ADDRESS, 0x05, 0);
                Serial.println("[TX] Night Light");
                break;

            case '3':
                IrSender.sendNEC(LIGHT_ADDRESS, 0x06, 0);
                Serial.println("[TX] Color Temperature Cycle");
                break;

            case '\r':
            case '\n':
                break;

            default:
                Serial.println("[ERROR] Invalid command");
                break;
        }
    }
}

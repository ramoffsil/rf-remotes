#pragma once
#include "esphome/core/component.h"
#include "esphome/core/hal.h"
#include "esphome/core/log.h"
#include "esphome/components/spi/spi.h"
#include <vector>

namespace esphome {
namespace rfm69_ook {

// RFM69 (HCW) in continuous mode: the ESP drives the DATA pin (DIO2) with
// precise microsecond timing. OOK or FSK. send_raw() takes ESPHome-style raw
// pulses: positive = high for N us, negative = low for N us.
class RFM69OOK : public Component,
                 public spi::SPIDevice<spi::BIT_ORDER_MSB_FIRST, spi::CLOCK_POLARITY_LOW,
                                       spi::CLOCK_PHASE_LEADING, spi::DATA_RATE_1MHZ> {
 public:
  void set_reset_pin(GPIOPin *pin) { this->reset_pin_ = pin; }
  void set_data_pin(InternalGPIOPin *pin) { this->data_pin_ = pin; }
  void set_frequency(uint32_t hz) { this->frequency_ = hz; }
  void set_bitrate(uint32_t bps) { this->bitrate_ = bps; }
  void set_ook_threshold(uint8_t thresh) { this->ook_threshold_ = thresh; }
  void set_fsk(bool fsk) { this->fsk_ = fsk; }
  void set_fdev(uint32_t hz) { this->fdev_ = hz; }
  void set_fei_debug(bool on) { this->fei_debug_ = on; }

  void setup() override {
    if (this->reset_pin_ != nullptr) {
      this->reset_pin_->setup();
      this->reset_pin_->digital_write(true);
      delay(1);
      this->reset_pin_->digital_write(false);
      delay(10);
    }
    this->spi_setup();

    uint8_t version = this->read_reg_(0x10);
    ESP_LOGCONFIG("rfm69_ook", "RFM69 RegVersion = 0x%02X (expected 0x24)", version);
    ESP_LOGCONFIG("rfm69_ook", "Modulation: %s, Fdev: %u Hz", this->fsk_ ? "FSK" : "OOK", (unsigned) this->fdev_);

    this->write_reg_(0x01, 0x04);  // RegOpMode: standby
    // RegDataModul: continuous mode without bit sync; 0x60 = FSK, 0x68 = OOK, no shaping
    this->write_reg_(0x02, this->fsk_ ? 0x60 : 0x68);

    uint32_t bitrate_val = 32000000UL / this->bitrate_;
    this->write_reg_(0x03, (bitrate_val >> 8) & 0xFF);
    this->write_reg_(0x04, bitrate_val & 0xFF);

    // RegFdev: FSK deviation (61.035 Hz steps), 0 in OOK
    uint32_t fdev_val = this->fsk_ ? (uint32_t) (((uint64_t) this->fdev_ << 19) / 32000000ULL) : 0;
    this->write_reg_(0x05, (fdev_val >> 8) & 0x3F);
    this->write_reg_(0x06, fdev_val & 0xFF);

    uint64_t frf = ((uint64_t) this->frequency_ << 19) / 32000000ULL;
    this->write_reg_(0x07, (frf >> 16) & 0xFF);
    this->write_reg_(0x08, (frf >> 8) & 0xFF);
    this->write_reg_(0x09, frf & 0xFF);

    // RX noise settings
    this->write_reg_(0x18, 0x88);  // RegLna: 200 ohms, automatic gain (AGC)
    // RegRxBw: OOK ~125 kHz (Mant 16 Exp 1); FSK ~62.5 kHz per side (Mant 16 Exp 3)
    this->write_reg_(0x19, this->fsk_ ? 0x43 : 0x41);
    this->write_reg_(0x1B, 0x40);  // RegOokPeak: automatic threshold (peak mode)
    this->write_reg_(0x1D, this->ook_threshold_);
    this->write_reg_(0x25, 0x00);  // RegDioMapping1: DIO2 = data

    this->enter_rx_();
  }

  // Diagnostic: while an FSK burst is received, measure the FEI continuously.
  // min = centre - fdev, max = centre + fdev (offset seen from the RFM69 frequency).
  // Useful to calibrate frequency_hz and fdev_hz against a real remote.
  void loop() override {
    if (!this->fsk_ || !this->fei_debug_)
      return;
    if (this->read_rssi_() < -85.0f)
      return;
    float fmin = 1e9f, fmax = -1e9f, sum = 0.0f, rmax = -200.0f;
    int n = 0;
    uint32_t start = millis();
    while (millis() - start < 300) {
      float rssi = this->read_rssi_();
      if (rssi < -85.0f)
        break;
      if (rssi > rmax)
        rmax = rssi;
      this->write_reg_(0x1E, 0x20);  // RegAfcFei: FeiStart
      uint32_t t0 = micros();
      bool done = true;
      while (!(this->read_reg_(0x1E) & 0x40)) {  // FeiDone
        if (micros() - t0 > 3000) {
          done = false;
          break;
        }
      }
      if (!done)
        continue;
      float f = (int16_t) ((this->read_reg_(0x21) << 8) | this->read_reg_(0x22)) * 61.035f;
      if (f < fmin)
        fmin = f;
      if (f > fmax)
        fmax = f;
      sum += f;
      n++;
    }
    if (n < 3)
      return;
    ESP_LOGI("rfm69_ook",
             "Burst: %d samples, RSSI max %.1f dBm | FEI min %+.0f, max %+.0f, mean %+.0f Hz | centre %+.0f Hz, "
             "fdev ~%.0f Hz",
             n, rmax, fmin, fmax, sum / n, (fmin + fmax) / 2.0f, (fmax - fmin) / 2.0f);
  }

  void send_raw(const std::vector<int32_t> &pulses, uint8_t repeats = 8, uint32_t wait_us = 2150) {
    if (this->data_pin_ == nullptr)
      return;

    this->data_pin_->pin_mode(gpio::FLAG_OUTPUT);
    this->data_pin_->digital_write(false);

    // High-power amplifier of the RFM69HCW (+20 dBm)
    this->write_reg_(0x01, 0x04);  // standby
    this->write_reg_(0x13, 0x0F);  // RegOcp: current limit off
    this->write_reg_(0x5A, 0x5D);  // RegTestPa1: high power 20 dBm
    this->write_reg_(0x5C, 0x7C);  // RegTestPa2: high power 20 dBm
    this->write_reg_(0x11, 0x7F);  // RegPaLevel: PA1 + PA2 on
    this->write_reg_(0x01, 0x0C);  // TX mode
    delayMicroseconds(500);

    portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;

    for (uint8_t r = 0; r < repeats; r++) {
      portENTER_CRITICAL(&mux);  // no Wi-Fi interrupts while the frame is sent
      int64_t target = esp_timer_get_time();
      for (int32_t p : pulses) {
        if (p > 0) {
          this->data_pin_->digital_write(true);
          target += p;
        } else {
          this->data_pin_->digital_write(false);
          target += (-p);
        }
        while (esp_timer_get_time() < target) {
        }
      }
      this->data_pin_->digital_write(false);
      portEXIT_CRITICAL(&mux);  // give Wi-Fi back between frames
      if (wait_us > 0)
        delayMicroseconds(wait_us);
    }

    this->enter_rx_();
    this->data_pin_->pin_mode(gpio::FLAG_INPUT);
    ESP_LOGI("rfm69_ook", "Transmission done (%d repeats)", repeats);
  }

 protected:
  float read_rssi_() {
    this->write_reg_(0x23, 0x01);  // RegRssiConfig: RssiStart
    uint32_t t0 = micros();
    while (!(this->read_reg_(0x23) & 0x02)) {  // RssiDone
      if (micros() - t0 > 2000)
        return -200.0f;
    }
    return -(float) this->read_reg_(0x24) / 2.0f;
  }

  void enter_rx_() {
    this->write_reg_(0x01, 0x04);  // standby
    this->write_reg_(0x5A, 0x55);  // RegTestPa1: normal (RX)
    this->write_reg_(0x5C, 0x70);  // RegTestPa2: normal (RX)
    this->write_reg_(0x13, 0x1A);  // RegOcp: default
    this->write_reg_(0x11, 0x9F);  // RegPaLevel: PA0 only (PA1/PA2 off in RX)
    this->write_reg_(0x01, 0x10);  // RX mode
  }

  uint8_t read_reg_(uint8_t addr) {
    this->enable();
    this->write_byte(addr & 0x7F);
    uint8_t val = this->read_byte();
    this->disable();
    return val;
  }
  void write_reg_(uint8_t addr, uint8_t value) {
    this->enable();
    this->write_byte(addr | 0x80);
    this->write_byte(value);
    this->disable();
  }

  GPIOPin *reset_pin_{nullptr};
  InternalGPIOPin *data_pin_{nullptr};
  uint32_t frequency_{868350000};
  uint32_t bitrate_{5000};
  uint8_t ook_threshold_{85};
  bool fsk_{false};
  uint32_t fdev_{30000};
  bool fei_debug_{false};
};

}  // namespace rfm69_ook
}  // namespace esphome

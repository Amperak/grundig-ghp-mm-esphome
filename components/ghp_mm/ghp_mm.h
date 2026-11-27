#pragma once

#include "esphome/core/component.h"
#include "esphome/core/hal.h"
#include "esphome/core/helpers.h"
#include "esphome/components/uart/uart.h"

#include <cmath>
#include <deque>
#include <map>
#include <string>
#include <vector>

namespace esphome {
namespace ghp_mm {

// Sbernice: jednotka (master) <-> ovladac GR-LC07 (slave 240), Modbus RTU 9600 8N1.
//  - jednotka zapisuje (0x10) provozni data do ovladace: 300-339, 400-404, 1000-1004
//  - jednotka cte (0x03) z ovladace nastaveni: 2000-2006, servisni 2100-2198
// ESP jen posloucha. Zapis (0x06) do ovladace se vklada hned po jeho odpovedi
// na cteni a jen do povolenych registru (viz is_write_allowed).

class GhpMm : public Component, public uart::UARTDevice {
 public:
  void setup() override;
  void loop() override;
  void dump_config() override;
  float get_setup_priority() const override { return setup_priority::DATA; }

  void set_flow_control_pin(GPIOPin *pin) { this->flow_control_pin_ = pin; }
  void set_slave_id(uint8_t id) { this->slave_id_ = id; }
  void set_log_frames(bool log) { this->log_frames_ = log; }
  // kazda zmena registru do logu (tag ghp_reg): "R adresa=nova (bylo stara)"
  void set_log_reg_changes(bool log) { this->log_reg_changes_ = log; }

  // --- registry videne na sbernici ---
  // Hodnota je platna, jen kdyz byla videt v poslednich max_age_ms.
  bool has_reg(uint16_t addr, uint32_t max_age_ms = 120000) const;
  int16_t reg(uint16_t addr, int16_t def = 0) const;
  // NAN, pokud registr nebyl videt (nebo je stary) -> v UI "nezname".
  float reg_f(uint16_t addr, float scale = 1.0f, uint32_t max_age_ms = 120000) const;

  // --- zapis ---
  static bool is_write_allowed(uint16_t addr, int16_t value);
  bool queue_write(uint16_t addr, int16_t value);
  void set_write_enabled(bool en);
  bool is_write_enabled() const { return this->write_enabled_; }

  // --- diagnostika ---
  uint32_t frames_ok() const { return this->frames_ok_; }
  uint32_t bad_bytes() const { return this->bad_bytes_; }
  uint32_t exceptions() const { return this->exceptions_; }
  uint32_t writes_sent() const { return this->writes_sent_; }
  uint32_t writes_confirmed() const { return this->writes_confirmed_; }
  uint32_t writes_failed() const { return this->writes_failed_; }
  size_t pending_writes() const { return this->write_queue_.size(); }
  // sekundy od posledniho platneho ramce, NAN pokud zadny nebyl
  float seconds_since_frame() const;

 protected:
  enum ParseResult { NEED_MORE, OK, BAD };

  struct Reg {
    int16_t value;
    uint32_t ts;
  };
  struct PendingWrite {
    uint16_t addr;
    int16_t value;
    uint8_t attempts;
  };

  static uint16_t crc16_(const uint8_t *data, size_t len);
  bool crc_ok_(size_t len) const;
  static bool is_stored_addr_(uint16_t addr);

  void parse_();
  ParseResult try_parse_(size_t &consumed);
  void store_regs_(uint16_t addr, const uint8_t *data, size_t count);
  void on_controller_read_response_(uint16_t addr, size_t count);
  void send_pending_write_();
  void log_frame_(const char *what, size_t len);
  static void hex_(const uint8_t *data, size_t len, char *buf, size_t buf_size);
  // diagnosticke okno po odeslani zapisu: loguje vse, co na sbernici prijde
  bool diag_active_() const { return int32_t(millis() - this->diag_until_ms_) < 0; }

  GPIOPin *flow_control_pin_{nullptr};
  uint8_t slave_id_{240};
  bool log_frames_{false};
  bool log_reg_changes_{false};
  bool write_enabled_{false};

  std::vector<uint8_t> rx_;
  std::map<uint16_t, Reg> regs_;
  std::deque<PendingWrite> write_queue_;

  // posledni videny pozadavek na cteni (0x03/0x04) - odpoved nese jen data
  uint8_t pending_fc_{0};
  uint16_t pending_addr_{0};
  uint16_t pending_qty_{0};

  uint32_t frames_ok_{0};
  uint32_t bad_bytes_{0};
  uint32_t exceptions_{0};
  // adresy dotazu, na ktere uz vyjimka byla zalogovana (dalsi se jen pocitaji)
  std::vector<uint32_t> logged_exceptions_;
  uint32_t writes_sent_{0};
  uint32_t writes_confirmed_{0};
  uint32_t writes_failed_{0};
  uint32_t last_frame_ms_{0};
  // casovani sbernice (pro diagnostiku vkladani zapisu)
  uint32_t last_byte_us_{0};   // kdy jsme naposledy cetli bajt
  uint32_t burst_gap_us_{0};   // ticho pred poslednim souvislym blokem bajtu
  uint32_t diag_until_ms_{0};
  // zapis se posila az po WRITE_GAP_US ticha po odpovedi ovladace
  bool write_armed_{false};
  uint32_t armed_byte_us_{0};
  bool have_frame_{false};

  HighFrequencyLoopRequester high_freq_;
};

}  // namespace ghp_mm
}  // namespace esphome

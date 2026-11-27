#include "ghp_mm.h"
#include "esphome/core/log.h"

namespace esphome {
namespace ghp_mm {

static const char *const TAG = "ghp_mm";

static const size_t RX_MAX = 512;
static const uint8_t MAX_WRITE_ATTEMPTS = 3;

void GhpMm::setup() {
  if (this->flow_control_pin_ != nullptr) {
    this->flow_control_pin_->setup();
    this->flow_control_pin_->digital_write(false);  // prijem
  }
  this->rx_.reserve(RX_MAX);
  // Bez toho se loop() vola jen kazdych ~16 ms a casova mezera po odpovedi
  // ovladace (kam vkladame zapis) by se casto minula.
  this->high_freq_.start();
}

void GhpMm::dump_config() {
  ESP_LOGCONFIG(TAG, "Grundig GHP-MM bus:");
  ESP_LOGCONFIG(TAG, "  Slave ID ovladace: %u", this->slave_id_);
  LOG_PIN("  Flow control pin: ", this->flow_control_pin_);
  ESP_LOGCONFIG(TAG, "  Logovani ramcu: %s", YESNO(this->log_frames_));
}

void GhpMm::loop() {
  uint8_t b;
  while (this->available()) {
    if (!this->read_byte(&b))
      break;
    if (this->rx_.size() >= RX_MAX) {
      // nikdy by nemelo nastat, parser bere bajty prubezne
      this->bad_bytes_ += RX_MAX / 2;
      this->rx_.erase(this->rx_.begin(), this->rx_.begin() + RX_MAX / 2);
    }
    this->rx_.push_back(b);
  }
  this->parse_();
}

// ---------------------------------------------------------------- CRC

uint16_t GhpMm::crc16_(const uint8_t *data, size_t len) {
  uint16_t crc = 0xFFFF;
  for (size_t i = 0; i < len; i++) {
    crc ^= data[i];
    for (uint8_t j = 0; j < 8; j++)
      crc = (crc & 1) ? (crc >> 1) ^ 0xA001 : (crc >> 1);
  }
  return crc;
}

bool GhpMm::crc_ok_(size_t len) const {
  if (len < 4 || this->rx_.size() < len)
    return false;
  uint16_t rx_crc = this->rx_[len - 2] | (uint16_t(this->rx_[len - 1]) << 8);
  return rx_crc == crc16_(this->rx_.data(), len - 2);
}

// ---------------------------------------------------------------- parser

void GhpMm::parse_() {
  while (this->rx_.size() >= 4) {
    if (this->rx_[0] != this->slave_id_) {
      // ramce pro jine slave (251, 224) nebo sum
      this->rx_.erase(this->rx_.begin());
      continue;
    }
    size_t consumed = 0;
    ParseResult r = this->try_parse_(consumed);
    if (r == NEED_MORE)
      return;
    if (r == BAD) {
      this->bad_bytes_++;
      this->rx_.erase(this->rx_.begin());
      continue;
    }
    this->frames_ok_++;
    this->last_frame_ms_ = millis();
    this->have_frame_ = true;
    this->rx_.erase(this->rx_.begin(), this->rx_.begin() + consumed);
  }
}

GhpMm::ParseResult GhpMm::try_parse_(size_t &consumed) {
  const size_t n = this->rx_.size();
  const uint8_t *p = this->rx_.data();
  const uint8_t fc = p[1];

  // vyjimka: id, fc|0x80, kod, crc
  if (fc & 0x80) {
    if (n < 5)
      return NEED_MORE;
    if (!this->crc_ok_(5))
      return BAD;
    ESP_LOGW(TAG, "Modbus vyjimka fc=0x%02X kod=%u", fc & 0x7F, p[2]);
    consumed = 5;
    return OK;
  }

  switch (fc) {
    case 0x03:
    case 0x04: {
      if (n < 8)
        return NEED_MORE;
      // pozadavek: id fc addr(2) qty(2) crc(2)
      if (this->crc_ok_(8)) {
        this->pending_fc_ = fc;
        this->pending_addr_ = (p[2] << 8) | p[3];
        this->pending_qty_ = (p[4] << 8) | p[5];
        this->log_frame_("cteni-pozadavek", 8);
        consumed = 8;
        return OK;
      }
      // odpoved: id fc bc data(bc) crc(2)
      uint8_t bc = p[2];
      if (bc == 0 || (bc & 1) || bc > 250)
        return BAD;
      size_t size = bc + 5;
      if (n < size)
        return NEED_MORE;
      if (!this->crc_ok_(size))
        return BAD;
      this->log_frame_("cteni-odpoved", size);
      if (this->pending_fc_ == fc && this->pending_qty_ * 2 == bc) {
        if (fc == 0x03) {
          this->store_regs_(this->pending_addr_, p + 3, bc / 2);
          this->on_controller_read_response_(this->pending_addr_, bc / 2);
        } else {
          // input registry 0..3: priznak "zmena servisniho nastaveni"
          this->store_regs_(60000 + this->pending_addr_, p + 3, bc / 2);
        }
      }
      this->pending_fc_ = 0;
      consumed = size;
      return OK;
    }

    case 0x10: {
      if (n < 8)
        return NEED_MORE;
      // odpoved: id 10 addr(2) qty(2) crc(2)
      if (this->crc_ok_(8)) {
        consumed = 8;
        return OK;
      }
      // pozadavek: id 10 addr(2) qty(2) bc data(bc) crc(2)
      uint16_t addr = (p[2] << 8) | p[3];
      uint16_t qty = (p[4] << 8) | p[5];
      uint8_t bc = p[6];
      if (bc == 0 || bc != qty * 2 || bc > 246)
        return BAD;
      size_t size = bc + 9;
      if (n < size)
        return NEED_MORE;
      if (!this->crc_ok_(size))
        return BAD;
      this->log_frame_("zapis-jednotky", size);
      this->store_regs_(addr, p + 7, qty);
      consumed = size;
      return OK;
    }

    case 0x06: {
      // pozadavek i odpoved: id 06 addr(2) val(2) crc(2)
      if (n < 8)
        return NEED_MORE;
      if (!this->crc_ok_(8))
        return BAD;
      this->log_frame_("zapis-registru", 8);
      consumed = 8;
      return OK;
    }

    default:
      return BAD;
  }
}

bool GhpMm::is_stored_addr_(uint16_t addr) {
  return (addr >= 100 && addr < 300) ||    // min/max servisnich nastaveni
         (addr >= 300 && addr < 420) ||    // provozni parametry
         (addr >= 1000 && addr < 1010) ||  // teploty + stav
         (addr >= 2000 && addr < 2010) ||  // nastaveni ovladace
         (addr >= 2100 && addr < 2200) ||  // servisni nastaveni
         (addr >= 60000 && addr < 60008);  // input registry
}

void GhpMm::store_regs_(uint16_t addr, const uint8_t *data, size_t count) {
  uint32_t now = millis();
  for (size_t i = 0; i < count; i++) {
    uint16_t a = addr + i;
    if (!is_stored_addr_(a))
      continue;
    int16_t v = int16_t((data[2 * i] << 8) | data[2 * i + 1]);
    this->regs_[a] = Reg{v, now};
  }
}

// ---------------------------------------------------------------- registry

bool GhpMm::has_reg(uint16_t addr, uint32_t max_age_ms) const {
  auto it = this->regs_.find(addr);
  if (it == this->regs_.end())
    return false;
  return (millis() - it->second.ts) <= max_age_ms;
}

int16_t GhpMm::reg(uint16_t addr, int16_t def) const {
  auto it = this->regs_.find(addr);
  return it == this->regs_.end() ? def : it->second.value;
}

float GhpMm::reg_f(uint16_t addr, float scale, uint32_t max_age_ms) const {
  if (!this->has_reg(addr, max_age_ms))
    return NAN;
  return this->reg(addr) * scale;
}

float GhpMm::seconds_since_frame() const {
  if (!this->have_frame_)
    return NAN;
  return (millis() - this->last_frame_ms_) / 1000.0f;
}

// ---------------------------------------------------------------- zapis

bool GhpMm::is_write_allowed(uint16_t addr, int16_t v) {
  switch (addr) {
    case 2000:  // rezim: 1 chlazeni, 2 topeni, 4 auto, 8 TUV, 9 chl+TUV, 10 top+TUV
      return v == 1 || v == 2 || v == 4 || v == 8 || v == 9 || v == 10;
    case 2001:  // zapnuto
      return v == 0 || v == 1;
    case 2003:  // zadana teplota chlazeni (NEOVERENO)
      return v >= 5 && v <= 30;
    case 2004:  // zadana teplota topeni
      return v >= 15 && v <= 60;
    case 2005:  // zadana teplota TUV
      return v >= 20 && v <= 65;
    default:
      return false;
  }
}

void GhpMm::set_write_enabled(bool en) {
  this->write_enabled_ = en;
  if (!en)
    this->write_queue_.clear();
  ESP_LOGI(TAG, "Zapis na sbernici %s", en ? "POVOLEN" : "zakazan");
}

bool GhpMm::queue_write(uint16_t addr, int16_t value) {
  if (!this->write_enabled_) {
    ESP_LOGW(TAG, "Zapis %u=%d odmitnut: zapis neni povolen", addr, value);
    return false;
  }
  if (!is_write_allowed(addr, value)) {
    ESP_LOGE(TAG, "Zapis %u=%d odmitnut: mimo povoleny rozsah", addr, value);
    return false;
  }
  for (auto &w : this->write_queue_) {
    if (w.addr == addr) {
      w.value = value;
      w.attempts = 0;
      return true;
    }
  }
  if (this->write_queue_.size() >= 8) {
    ESP_LOGW(TAG, "Fronta zapisu je plna");
    return false;
  }
  this->write_queue_.push_back(PendingWrite{addr, value, 0});
  ESP_LOGI(TAG, "Zapis %u=%d zarazen", addr, value);
  return true;
}

void GhpMm::on_controller_read_response_(uint16_t addr, size_t count) {
  // 1) potvrzeni/selhani drivejsich zapisu podle prave prectenych hodnot
  for (auto it = this->write_queue_.begin(); it != this->write_queue_.end();) {
    bool covered = it->addr >= addr && it->addr < addr + count;
    if (covered && it->attempts > 0) {
      if (this->reg(it->addr) == it->value) {
        ESP_LOGI(TAG, "Zapis %u=%d potvrzen", it->addr, it->value);
        this->writes_confirmed_++;
        it = this->write_queue_.erase(it);
        continue;
      }
      if (it->attempts >= MAX_WRITE_ATTEMPTS) {
        ESP_LOGE(TAG, "Zapis %u=%d se nepotvrdil po %u pokusech", it->addr, it->value, it->attempts);
        this->writes_failed_++;
        it = this->write_queue_.erase(it);
        continue;
      }
    }
    ++it;
  }
  // 2) ovladac prave odpovedel -> sbernice je volna, vlozime max. jeden zapis
  this->send_pending_write_();
}

void GhpMm::send_pending_write_() {
  if (!this->write_enabled_ || this->write_queue_.empty())
    return;
  if (this->available())  // jednotka uz zase vysila, nerusit
    return;
  PendingWrite &w = this->write_queue_.front();
  uint8_t f[8];
  f[0] = this->slave_id_;
  f[1] = 0x06;
  f[2] = w.addr >> 8;
  f[3] = w.addr & 0xFF;
  f[4] = uint16_t(w.value) >> 8;
  f[5] = uint16_t(w.value) & 0xFF;
  uint16_t crc = crc16_(f, 6);
  f[6] = crc & 0xFF;
  f[7] = crc >> 8;

  if (this->flow_control_pin_ != nullptr)
    this->flow_control_pin_->digital_write(true);
  this->write_array(f, sizeof(f));
  this->flush();
  if (this->flow_control_pin_ != nullptr)
    this->flow_control_pin_->digital_write(false);

  w.attempts++;
  this->writes_sent_++;
  ESP_LOGI(TAG, "Odeslan zapis %u=%d (pokus %u)", w.addr, w.value, w.attempts);
  // presun na konec, at jeden nepotvrzeny zapis neblokuje ostatni
  if (this->write_queue_.size() > 1) {
    PendingWrite tmp = w;
    this->write_queue_.pop_front();
    this->write_queue_.push_back(tmp);
  }
}

void GhpMm::log_frame_(const char *what, size_t len) {
  if (!this->log_frames_)
    return;
  static const char HEX_CHARS[] = "0123456789ABCDEF";
  char buf[3 * 64 + 4];
  size_t n = len > 64 ? 64 : len, pos = 0;
  for (size_t i = 0; i < n; i++) {
    buf[pos++] = HEX_CHARS[this->rx_[i] >> 4];
    buf[pos++] = HEX_CHARS[this->rx_[i] & 0x0F];
    buf[pos++] = ' ';
  }
  if (len > n) {
    buf[pos++] = '.';
    buf[pos++] = '.';
  }
  buf[pos] = '\0';
  ESP_LOGD(TAG, "%s (%u B): %s", what, (unsigned) len, buf);
}

}  // namespace ghp_mm
}  // namespace esphome

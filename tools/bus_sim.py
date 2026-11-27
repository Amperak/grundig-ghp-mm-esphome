#!/usr/bin/env python3
"""Simulator sbernice GHP-MM pro test brany bez tepelneho cerpadla.

PC s USB-RS485 prevodnikem hraje obe strany: jednotku (master) i ovladac
GR-LC07 (slave 240). Posila stejne typy ramcu jako skutecna sbernice
(podle popisu v a1bert01/GHP-MM-sniffer) a po kazde odpovedi ovladace
na cteni 2000 chvili posloucha, jestli ESP neposlalo zapis 0x06.
Prijaty zapis zapocita do stavu ovladace, takze ESP pri dalsim cteni
uvidi novou hodnotu a zapis potvrdi.

Pouziti:
  .venv\\Scripts\\python -I tools\\bus_sim.py --port COM8
  .venv\\Scripts\\python -I tools\\bus_sim.py --port COM8 --cycles 20
"""

import argparse
import struct
import sys
import time

import serial

SLAVE = 240


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def frame(body: bytes) -> bytes:
    return body + struct.pack("<H", crc16(body))


def regs_bytes(values) -> bytes:
    return b"".join(struct.pack(">h", v) for v in values)


class Sim:
    def __init__(self, port: str, verbose: bool):
        self.ser = serial.Serial(port, 9600, bytesize=8, parity="N", stopbits=1, timeout=0)
        self.verbose = verbose
        self.char_time = 11 / 9600  # 1 start + 8 data + 1 stop (+rezerva)
        self.writes_seen = []
        self.bad_rx = 0
        self.pending = b""
        # stav ovladace (2000-2006): rezim, zapnuto, priznaky, chl., top., TUV, ?
        self.ctrl = [8, 1, 16, 20, 26, 43, 27]
        self.t = 0

    # -- nizka uroven --------------------------------------------------
    def send(self, data: bytes):
        self.ser.write(data)
        self.ser.flush()
        time.sleep(len(data) * self.char_time + 0.004)
        # nektere prevodniky vraci vlastni vysilani (echo) - zahodit, zbytek
        # (napr. zapis ESP hned po nasi odpovedi) si nechat pro listen()
        rx = self.ser.read(4096)
        if rx.startswith(data):
            rx = rx[len(data):]
        self.pending += rx
        if self.verbose:
            print("  TX", data.hex(" "))
        time.sleep(0.005)  # mezera mezi ramci (>3,5 znaku)

    def listen(self, seconds: float) -> bytes:
        end = time.time() + seconds
        buf, self.pending = self.pending, b""
        while time.time() < end:
            chunk = self.ser.read(256)
            if chunk:
                buf += chunk
                end = max(end, time.time() + 0.02)  # dobrat zbytek ramce
            else:
                time.sleep(0.002)
        return buf

    # -- ramce jako na skutecne sbernici --------------------------------
    def unit_write(self, addr: int, values):
        """Jednotka zapisuje do ovladace (0x10) + odpoved ovladace."""
        data = regs_bytes(values)
        self.send(frame(struct.pack(">BBHHB", SLAVE, 0x10, addr, len(values), len(data)) + data))
        self.send(frame(struct.pack(">BBHH", SLAVE, 0x10, addr, len(values))))

    def unit_read(self, fc: int, addr: int, values):
        """Jednotka cte z ovladace (0x03/0x04) + odpoved ovladace."""
        self.send(frame(struct.pack(">BBHH", SLAVE, fc, addr, len(values))))
        data = regs_bytes(values)
        self.send(frame(struct.pack(">BBB", SLAVE, fc, len(data)) + data))

    def check_esp_write(self):
        """Po odpovedi ovladace posloucha zapis z ESP a odpovi jako ovladac."""
        rx = self.listen(0.15)
        if not rx:
            return
        if len(rx) >= 8 and rx[0] == SLAVE and rx[1] == 0x06 and crc16(rx[:6]) == struct.unpack("<H", rx[6:8])[0]:
            addr, value = struct.unpack(">Hh", rx[2:6])
            print(f"[ESP ZAPIS] registr {addr} = {value}   ramec: {rx[:8].hex(' ')}")
            self.writes_seen.append((addr, value))
            if 2000 <= addr <= 2006:
                self.ctrl[addr - 2000] = value
            self.send(rx[:8])  # ovladac potvrdi zapis ozvenou
        else:
            self.bad_rx += 1
            print(f"[?] neocekavana data ({len(rx)} B): {rx[:32].hex(' ')}")

    def cycle(self):
        self.t += 1
        # mirne menici se hodnoty, at je na webu videt, ze se data hybou
        ambient = 5 + (self.t % 6)
        ret, dhw, out = 30, 44 + (self.t % 3), 35
        status = 2 if (self.t % 10) == 0 else 0  # obcas "odmrazovani"
        self.unit_write(300, [52, 96, ambient, out, 70, 2, -1, 1, 1, 0, 1, 0, 0, 0, 0, 3])
        self.unit_write(316, [23, 0, 0, 0, 320, 4, 25, 30, 55, 0, 12, 10, dhw, ret, 2, 60])
        self.unit_write(332, [-3, 0, 0, 15, 18, 12, 60, 2])
        self.unit_write(1000, [status, ret, dhw, out, 0])
        # ramec pro jineho slave (na skutecne sbernici je take, bez odpovedi)
        self.send(frame(struct.pack(">BBHHB", 251, 0x10, 400, 1, 2) + regs_bytes([1])))
        self.pending = b""  # data mimo okno po cteni 2000 nas nezajimaji
        self.unit_read(0x03, 2000, self.ctrl)
        self.check_esp_write()
        self.unit_read(0x04, 0, [0, 0, 0, 0])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", required=True, help="COM port USB-RS485 prevodniku")
    ap.add_argument("--cycles", type=int, default=0, help="pocet cyklu (0 = do Ctrl+C)")
    ap.add_argument("--period", type=float, default=1.0, help="perioda cyklu v s")
    ap.add_argument("-v", "--verbose", action="store_true", help="vypisovat vsechny ramce")
    args = ap.parse_args()

    sim = Sim(args.port, args.verbose)
    print(f"Simulator bezi na {args.port}, 9600 8N1. Ctrl+C ukonci.")
    n = 0
    try:
        while args.cycles == 0 or n < args.cycles:
            start = time.time()
            sim.cycle()
            n += 1
            print(f"cyklus {n}: ovladac 2000-2006 = {sim.ctrl}", flush=True)
            time.sleep(max(0.0, args.period - (time.time() - start)))
    except KeyboardInterrupt:
        pass
    finally:
        sim.ser.close()
    print(f"\nHotovo: {n} cyklu, zapisu z ESP: {len(sim.writes_seen)}, chybnych prijmu: {sim.bad_rx}")
    for addr, value in sim.writes_seen:
        print(f"  zapis {addr} = {value}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

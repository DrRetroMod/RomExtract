"""AES helpers (via the 'cryptography' package) and key discovery for
Switch (prod.keys / title.keys), Wii and Wii U (common keys from a keys file
or OTP, and Wii U disc keys).

Keys are read only from files on this computer and are never written to
reports, logs or output."""
from __future__ import annotations

import os
import re
from typing import Dict, List, Optional

try:
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    _OK = True
except Exception:  # pragma: no cover
    _OK = False


class CryptoMissing(Exception):
    pass


class KeyMissing(Exception):
    pass


def available() -> bool:
    return _OK


def _need():
    if not _OK:
        raise CryptoMissing("Install the 'cryptography' Python package to read encrypted images")


def aes_ecb_decrypt(key, data):
    _need()
    d = Cipher(algorithms.AES(key), modes.ECB()).decryptor()
    return d.update(data) + d.finalize()


def aes_cbc_decrypt(key, iv, data):
    _need()
    d = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
    return d.update(data) + d.finalize()


def aes_ctr_decrypt(key, counter16, data):
    _need()
    d = Cipher(algorithms.AES(key), modes.CTR(counter16)).decryptor()
    return d.update(data) + d.finalize()


def aes_xts_decrypt_nintendo(key32, data, sector_start=0, sector_size=0x200):
    """Switch NCA header crypto: XTS with a big-endian sector-number tweak."""
    _need()
    out = bytearray()
    for i in range(0, len(data), sector_size):
        tweak = (sector_start + i // sector_size).to_bytes(16, "big")
        d = Cipher(algorithms.AES(key32), modes.XTS(tweak)).decryptor()
        out += d.update(data[i:i + sector_size]) + d.finalize()
    return bytes(out)


def key_bytes(data: bytes) -> Optional[bytes]:
    """The key in a small key file: 16 raw bytes, or 32 hex digits."""
    if len(data) == 16:
        return data
    m = re.fullmatch(rb"\s*([0-9A-Fa-f]{32})\s*", data)
    return bytes.fromhex(m.group(1).decode()) if m else None


class Keyring:
    """Collects keys from user-supplied files plus well-known locations."""

    def __init__(self):
        self.switch: Dict[str, bytes] = {}
        self.title_keys: Dict[bytes, bytes] = {}
        self.wii_common: List[bytes] = []
        self.wiiu_common: List[bytes] = []
        self.loose: List[bytes] = []        # keys with no name: Wii U disc keys, Cemu's keys.txt
        self.sources: List[str] = []

    def load_file(self, path: str):
        try:
            if os.path.getsize(path) > 4 << 20:
                return
            name = os.path.basename(path).lower()
            data = open(path, "rb").read()
        except OSError:
            return
        if name == "otp.bin" or (len(data) in (0x80, 0x400) and name.endswith(".bin")):
            # Wii OTP: common key at 0x14. Wii U OTP bank 0 has the same layout.
            if len(data) >= 0x24:
                k = data[0x14:0x24]
                if k not in self.wii_common and any(k):
                    self.wii_common.append(k)
                    self.sources.append("Wii common key candidate: " + path)
            if len(data) == 0x400:          # Wii U OTP: its own common key is in bank 7
                k = data[0xE0:0xF0]
                if k not in self.wiiu_common and any(k):
                    self.wiiu_common.append(k)
                    self.sources.append("Wii U common key: " + path)
            return
        if len(data) == 16 and name.endswith((".key", ".bin")):
            if data not in self.wii_common:
                self.wii_common.append(data)
                self.sources.append("Wii common key: " + path)
            if data not in self.loose:
                self.loose.append(data)
            return
        text = data.decode("utf-8", "replace")
        count = lambda: sum(map(len, (self.switch, self.title_keys, self.wii_common, self.wiiu_common, self.loose)))
        n_before = count()
        for line in text.splitlines():
            m = re.match(r"\s*([0-9A-Za-z_]+)\s*[=:,]\s*([0-9A-Fa-f]{32,64})\s*$", line)
            if not m:
                m = re.match(r"\s*([0-9A-Fa-f]{32})\s*(?:[#;/].*)?$", line)
                if m and bytes.fromhex(m.group(1)) not in self.loose:
                    self.loose.append(bytes.fromhex(m.group(1)))
                continue
            k, v = m.group(1).lower(), bytes.fromhex(m.group(2))
            if re.fullmatch(r"[0-9a-f]{32}", k) and len(v) == 16:
                self.title_keys[bytes.fromhex(k)] = v
            elif k in ("common_key", "wii_common_key", "commonkey"):
                if v not in self.wii_common:
                    self.wii_common.append(v)
            elif k in ("wiiu_common_key", "wii_u_common_key", "wiiu_common", "wiiucommonkey"):
                if v not in self.wiiu_common:
                    self.wiiu_common.append(v)
            else:
                self.switch[k] = v
        if count() > n_before:
            self.sources.append(path)

    def autodetect(self):
        home = os.path.expanduser("~")
        cands = [
            "Library/Application Support/Ryujinx/system/prod.keys",
            "Library/Application Support/Ryujinx/system/title.keys",
            ".config/Ryujinx/system/prod.keys", ".config/Ryujinx/system/title.keys",
            ".switch/prod.keys", ".switch/title.keys",
            "Library/Application Support/yuzu/keys/prod.keys",
            "Library/Application Support/yuzu/keys/title.keys",
            ".local/share/yuzu/keys/prod.keys", ".local/share/yuzu/keys/title.keys",
            "Library/Application Support/Dolphin/Wii/keys.bin",
            "Library/Application Support/Cemu/keys.txt", ".local/share/Cemu/keys.txt",
        ]
        for c in cands:
            p = os.path.join(home, c)
            if os.path.isfile(p):
                self.load_file(p)

    def get(self, name: str) -> Optional[bytes]:
        return self.switch.get(name)

    def summary(self):
        return {"switch_keys": len(self.switch), "title_keys": len(self.title_keys),
                "wii_common_keys": len(self.wii_common),
                "wiiu_common_keys": len(self.wiiu_common), "loose_keys": len(self.loose), "sources": list(self.sources)}

"""AI opsional untuk membaca tulisan tangan isian dan uraian.

Bawaan: Tanpa AI. Guru boleh memilih penyedia lokal (Ollama, LM Studio)
atau online (Google Gemini, OpenAI, Groq) dengan API key milik guru.
AI hanya menerima potongan kotak jawaban (tanpa nama dan No. Absen), dan
hasilnya selalu berupa usulan yang ditinjau guru.

Hanya memakai pustaka bawaan Python (urllib), tanpa paket tambahan.
"""
from __future__ import annotations

import base64
import json
import re
import urllib.error
import urllib.request

import cv2
import numpy as np

PENYEDIA = {
    "none": {"nama": "Tanpa AI", "jenis": "Tanpa AI", "key": False, "lokal": False, "model": "", "alamat": "",
             "situs": "", "catatan": "Isian dan uraian dinilai dari tanda koreksi guru (mode PG + koreksi manual) "
                                     "atau tidak dinilai (mode Hanya PG). Tidak butuh internet atau komputer kuat."},
    "gemini": {"nama": "Google Gemini", "jenis": "Online", "key": True, "lokal": False, "model": "gemini-2.5-flash",
               "alamat": "https://generativelanguage.googleapis.com", "situs": "ai.google.dev",
               "catatan": "Kuota gratis terbatas per menit. Butuh API key."},
    "openai": {"nama": "OpenAI", "jenis": "Online, berbayar", "key": True, "lokal": False, "model": "gpt-4o-mini",
               "alamat": "https://api.openai.com/v1", "situs": "platform.openai.com",
               "catatan": "Dibayar per pemakaian. Butuh API key."},
    "groq": {"nama": "Groq (gratis dan cepat)", "jenis": "Online", "key": True, "lokal": False,
             "model": "meta-llama/llama-4-scout-17b-16e-instruct", "alamat": "https://api.groq.com/openai/v1",
             "situs": "console.groq.com", "catatan": "Kuota gratis terbatas. Butuh API key."},
    "ollama": {"nama": "Ollama (lokal, tanpa internet)", "jenis": "Lokal", "key": False, "lokal": True,
               "model": "qwen2.5vl:7b", "alamat": "http://localhost:11434", "situs": "ollama.com",
               "catatan": "Jalan di komputer ini. Butuh komputer yang cukup kuat."},
    "lmstudio": {"nama": "LM Studio (lokal)", "jenis": "Lokal", "key": False, "lokal": True, "model": "",
                 "alamat": "http://localhost:1234/v1", "situs": "lmstudio.ai",
                 "catatan": "Jalan di komputer ini. Butuh komputer yang cukup kuat."},
}

PROMPT_ISIAN = (
    "Gambar ini berisi tulisan tangan siswa SD untuk satu jawaban isian singkat. "
    "Salin PERSIS tulisan itu huruf demi huruf. Jangan memperbaiki ejaan, jangan menambah kata, "
    "dan jangan menjawab soalnya. Jika kotak kosong atau hanya berisi coretan, tulis tanda -. "
    "Keluarkan hanya teks salinannya, tanpa penjelasan."
)

PROMPT_URAIAN = (
    "Gambar ini berisi tulisan tangan siswa SD untuk satu soal uraian. "
    "1) Salin PERSIS tulisannya tanpa memperbaiki ejaan. "
    "2) Bandingkan dengan pedoman guru berikut: \"{pedoman}\". "
    "Beri level 0 (kosong atau salah), 1 (sebagian benar), atau 2 (benar dan lengkap). "
    "Jangan menganggap benar hal yang tidak tertulis di gambar. "
    "Jawab HANYA dengan JSON: {{\"tulisan\": \"...\", \"level\": 0}}"
)

PROMPT_URAIAN_SALIN = (
    "Gambar ini berisi tulisan tangan siswa SD untuk satu soal uraian. "
    "Salin PERSIS tulisannya tanpa memperbaiki ejaan. Jika kosong tulis -. Keluarkan hanya salinannya."
)


class GalatAI(Exception):
    pass


def png_base64(gambar: np.ndarray) -> str:
    ok, buf = cv2.imencode(".png", gambar)
    if not ok:
        raise GalatAI("Potongan gambar tidak bisa dibuat")
    return base64.b64encode(buf.tobytes()).decode("ascii")


def siapkan_potongan(gambar: np.ndarray) -> np.ndarray:
    """Pertegas tulisan tipis dan perbesar potongan kecil sebelum dikirim."""
    g = gambar
    if g.shape[0] < 120:
        g = cv2.resize(g, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    g = cv2.normalize(g, None, 0, 255, cv2.NORM_MINMAX)
    return g


def _post(url: str, body: dict, headers: dict, batas_waktu: int) -> dict:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=batas_waktu) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        isi = e.read().decode("utf-8", errors="ignore")[:300]
        if e.code in (401, 403):
            raise GalatAI("API key ditolak. Periksa kembali API key.") from e
        if e.code == 429:
            raise GalatAI("Kuota habis atau terlalu banyak permintaan. Coba lagi nanti.") from e
        if e.code == 404:
            raise GalatAI("Model tidak ditemukan. Periksa nama model.") from e
        raise GalatAI(f"Server AI menjawab galat {e.code}: {isi}") from e
    except urllib.error.URLError as e:
        raise GalatAI(f"Tidak bisa terhubung ke {url.split('/')[2]}. Periksa internet atau alamat server.") from e
    except TimeoutError as e:
        raise GalatAI("Server AI terlalu lama menjawab.") from e


class KlienAI:
    def __init__(self, pengaturan_ai: dict):
        self.id = pengaturan_ai.get("penyedia", "none")
        info = PENYEDIA.get(self.id, PENYEDIA["none"])
        self.info = info
        self.key = (pengaturan_ai.get("api_key", {}) or {}).get(self.id, "").strip()
        self.model = ((pengaturan_ai.get("model", {}) or {}).get(self.id) or info["model"]).strip()
        self.alamat = ((pengaturan_ai.get("alamat", {}) or {}).get(self.id) or info["alamat"]).rstrip("/")
        self.batas_waktu = 120 if info["lokal"] else 60

    @property
    def aktif(self) -> bool:
        return self.id != "none"

    def tanda(self) -> str:
        return f"{self.id}:{self.model}"

    def tanya(self, prompt: str, gambar: np.ndarray) -> str:
        if not self.aktif:
            raise GalatAI("Penyedia AI belum dipilih")
        if self.info["key"] and not self.key:
            raise GalatAI("API key belum diisi")
        if not self.model:
            raise GalatAI("Nama model belum diisi")
        b64 = png_base64(gambar)
        if self.id == "gemini":
            url = f"{self.alamat}/v1beta/models/{self.model}:generateContent"
            body = {"contents": [{"parts": [{"text": prompt},
                                            {"inline_data": {"mime_type": "image/png", "data": b64}}]}],
                    "generationConfig": {"temperature": 0}}
            r = _post(url, body, {"x-goog-api-key": self.key}, self.batas_waktu)
            try:
                return "".join(p.get("text", "") for p in r["candidates"][0]["content"]["parts"]).strip()
            except (KeyError, IndexError) as e:
                raise GalatAI("Jawaban Gemini tidak berisi teks") from e
        if self.id == "ollama":
            url = f"{self.alamat}/api/chat"
            body = {"model": self.model, "stream": False, "options": {"temperature": 0},
                    "messages": [{"role": "user", "content": prompt, "images": [b64]}]}
            r = _post(url, body, {}, self.batas_waktu)
            return (r.get("message", {}) or {}).get("content", "").strip()
        # OpenAI, Groq, LM Studio: format chat completions yang sama.
        url = f"{self.alamat}/chat/completions"
        body = {"model": self.model, "temperature": 0, "messages": [{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}}]}]}
        headers = {"Authorization": f"Bearer {self.key}"} if self.key else {}
        r = _post(url, body, headers, self.batas_waktu)
        try:
            return (r["choices"][0]["message"]["content"] or "").strip()
        except (KeyError, IndexError) as e:
            raise GalatAI("Jawaban AI tidak berisi teks") from e

    def tes(self) -> str:
        """Kirim gambar kecil berisi tulisan 'OK' untuk memeriksa koneksi."""
        img = np.full((60, 160), 255, np.uint8)
        cv2.putText(img, "OK 12", (10, 42), cv2.FONT_HERSHEY_SIMPLEX, 1.2, 0, 2)
        teks = self.tanya("Salin tulisan pada gambar ini. Keluarkan hanya tulisannya.", img)
        if not teks:
            raise GalatAI("Model menjawab kosong. Pastikan model bisa membaca gambar (vision).")
        return teks

    def baca_isian(self, gambar: np.ndarray) -> dict:
        teks = self.tanya(PROMPT_ISIAN, siapkan_potongan(gambar))
        teks = teks.strip().strip('"').strip()
        return {"teks": "" if teks == "-" else teks, "model": self.tanda()}

    def baca_uraian(self, gambar: np.ndarray, pedoman: str) -> dict:
        if not pedoman.strip():
            teks = self.tanya(PROMPT_URAIAN_SALIN, siapkan_potongan(gambar)).strip()
            return {"teks": "" if teks == "-" else teks, "level": None, "model": self.tanda()}
        jawab = self.tanya(PROMPT_URAIAN.format(pedoman=pedoman.replace('"', "'")), siapkan_potongan(gambar))
        m = re.search(r"\{.*\}", jawab, re.S)
        teks, level = jawab, None
        if m:
            try:
                d = json.loads(m.group(0))
                teks = str(d.get("tulisan", "")).strip()
                lv = d.get("level")
                level = int(lv) if lv in (0, 1, 2, "0", "1", "2") else None
            except (ValueError, TypeError):
                pass
        if not re.search(r"[A-Za-z0-9]", teks or ""):
            level = 0 if level is not None else None
        return {"teks": "" if teks == "-" else teks, "level": level, "model": self.tanda()}

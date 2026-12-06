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
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable

import cv2
import numpy as np

PENYEDIA = {
    "none": {"nama": "Tanpa AI", "jenis": "Tanpa AI", "key": False, "lokal": False, "model": "",
             "daftar_model": [], "alamat": "", "situs": "",
             "catatan": "Isian dan uraian dinilai dari tanda koreksi guru (mode PG + koreksi manual) "
                        "atau tidak dinilai (mode Hanya PG). Tidak butuh internet atau komputer kuat."},
    "gemini": {"nama": "Google Gemini", "jenis": "Online", "key": True, "lokal": False, "model": "gemini-4-hydrogen",
               "daftar_model": [
                   "gemini-4-hydrogen",
                   "gemini-3.5-flash-lite",
                   "gemini-3.1-flash-lite",
                   "gemini-4-argon",
                   "gemini-4-neon",
                   "gemini-4-carbon",
               ],
               "alamat": "https://generativelanguage.googleapis.com", "situs": "ai.google.dev",
               "catatan": "Kuota gratis terbatas per menit. Butuh API key."},
    "openai": {"nama": "OpenAI", "jenis": "Online · berbayar", "key": True, "lokal": False, "model": "gpt-4o-mini",
               "daftar_model": ["gpt-4o-mini", "gpt-4o"],
               "alamat": "https://api.openai.com/v1", "situs": "platform.openai.com",
               "catatan": "Dibayar per pemakaian. Butuh API key."},
    "groq": {"nama": "Groq (gratis dan cepat)", "jenis": "Online", "key": True, "lokal": False,
             "model": "meta-llama/llama-4-scout-17b-16e-instruct",
             "daftar_model": [
                 "meta-llama/llama-4-scout-17b-16e-instruct",
                 "meta-llama/llama-4-maverick-17b-128e-instruct",
             ],
             "alamat": "https://api.groq.com/openai/v1",
             "situs": "console.groq.com", "catatan": "Kuota gratis terbatas. Butuh API key."},
    "ollama": {"nama": "Ollama (lokal, tanpa internet)", "jenis": "Lokal", "key": False, "lokal": True,
               "model": "qwen2.5vl:7b",
               "daftar_model": ["qwen2.5vl:7b", "qwen2.5vl:3b", "llama3.2-vision"],
               "alamat": "http://localhost:11434", "situs": "ollama.com",
               "catatan": "Jalan di komputer ini. Butuh komputer yang cukup kuat."},
    "lmstudio": {"nama": "LM Studio (lokal)", "jenis": "Lokal", "key": False, "lokal": True, "model": "",
                 "daftar_model": [],
                 "alamat": "http://localhost:1234", "situs": "lmstudio.ai",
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


def gambar_base64(gambar: np.ndarray) -> tuple[str, str]:
    """Kembalikan (mime_type, base64). Pakai PNG untuk potongan kecil, JPEG untuk halaman besar."""
    h, w = gambar.shape[:2]
    if max(h, w) > 640:
        ok, buf = cv2.imencode(".jpg", gambar, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        if ok:
            return "image/jpeg", base64.b64encode(buf.tobytes()).decode("ascii")
    return "image/png", png_base64(gambar)


def siapkan_potongan(gambar: np.ndarray) -> np.ndarray:
    """Pertegas tulisan tipis dan perbesar potongan kecil sebelum dikirim."""
    g = gambar
    if g.shape[0] < 120:
        g = cv2.resize(g, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    g = cv2.normalize(g, None, 0, 255, cv2.NORM_MINMAX)
    return g


def normalisasi_alamat(alamat: str, penyedia_id: str) -> str:
    a = (alamat or "").strip().rstrip("/")
    if not a:
        return ""
    if not re.match(r"^https?://", a, re.I):
        a = "http://" + a
    if penyedia_id == "lmstudio" and not a.endswith("/v1"):
        a = a + "/v1"
    return a


def _host(url: str) -> str:
    return urllib.parse.urlparse(url).netloc or url


def _post(url: str, body: dict, headers: dict, batas_waktu: int,
          ulang_429: int = 2, tidur: Callable[[float], None] = time.sleep) -> dict:
    data = json.dumps(body).encode("utf-8")
    for coba in range(ulang_429 + 1):
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers})
        try:
            with urllib.request.urlopen(req, timeout=batas_waktu) as r:
                mentah = r.read().decode("utf-8", errors="replace")
            try:
                return json.loads(mentah)
            except json.JSONDecodeError as e:
                raise GalatAI("Server AI mengirim respons yang tidak valid (bukan JSON).") from e
        except urllib.error.HTTPError as e:
            isi = e.read().decode("utf-8", errors="ignore")[:300]
            if e.code in (401, 403):
                raise GalatAI("API key ditolak. Periksa kembali API key.") from e
            if e.code in (429, 502, 503, 504):
                if coba < ulang_429:
                    jeda = 2.0 * (coba + 1)
                    try:
                        ra = e.headers.get("Retry-After") if e.headers else None
                        if ra:
                            jeda = min(8.0, max(0.5, float(ra)))
                    except (TypeError, ValueError):
                        pass
                    tidur(jeda)
                    continue
                if e.code == 429:
                    raise GalatAI("Kuota habis atau terlalu banyak permintaan. Coba lagi nanti.") from e
                raise GalatAI(
                    f"Server AI sedang sibuk sementara (galat {e.code}). "
                    "Coba lagi beberapa saat lagi, atau ganti nama model (mis. gemini-3.5-flash-lite)."
                ) from e
            if e.code == 404:
                raise GalatAI("Model atau alamat endpoint tidak ditemukan. Periksa nama model dan alamat server.") from e
            raise GalatAI(f"Server AI menjawab galat {e.code}: {isi}") from e
        except urllib.error.URLError as e:
            raise GalatAI(f"Tidak bisa terhubung ke {_host(url)}. Periksa internet atau alamat server.") from e
        except TimeoutError as e:
            raise GalatAI("Server AI terlalu lama menjawab.") from e
    raise GalatAI("Permintaan ke server AI gagal.")


def _ekstrak_teks_gemini(resp: dict) -> str:
    """Ambil teks keluaran terakhir dari respons Gemini Interactions API (steps maupun outputs)."""
    steps = resp.get("steps") or []
    bagian: list[str] = []
    for step in reversed(steps):
        if step.get("type") == "model_output":
            for item in step.get("content") or []:
                if item.get("type") == "text" and item.get("text"):
                    bagian.append(str(item["text"]))
            if bagian:
                return "".join(bagian).strip()
    outputs = resp.get("outputs") or []
    for item in outputs:
        if item.get("type") == "text" and item.get("text"):
            bagian.append(str(item["text"]))
    return "".join(bagian).strip()


def _urai_json_uraian(jawab: str) -> tuple[str, int | None]:
    """Ekstrak (tulisan, level 0..2) dari jawaban AI yang mungkin berbungkus markdown/komentar."""
    bersih = re.sub(r"^```(?:json)?\s*|\s*```$", "", (jawab or "").strip(), flags=re.I | re.M)
    dec = json.JSONDecoder()
    data = None
    for i, ch in enumerate(bersih):
        if ch == "{":
            try:
                obj, _ = dec.raw_decode(bersih, i)
                if isinstance(obj, dict) and ("tulisan" in obj or "level" in obj):
                    data = obj
                    break
            except json.JSONDecodeError:
                continue
    if data is not None:
        teks = str(data.get("tulisan", "")).strip()
        lv = data.get("level")
        level: int | None = None
        if isinstance(lv, bool):
            level = None
        elif isinstance(lv, (int, float)) and lv in (0, 1, 2):
            level = int(lv)
        elif isinstance(lv, str) and lv.strip() in ("0", "1", "2"):
            level = int(lv.strip())
        return teks, level

    # Fallback ringan bila JSON tidak utuh namun menyebut "level": 0/1/2
    m_lv = re.search(r'"level"\s*:\s*([012])\b', bersih)
    return bersih, (int(m_lv.group(1)) if m_lv else None)


class KlienAI:
    def __init__(self, pengaturan_ai: dict, tidur: Callable[[float], None] = time.sleep):
        self.id = pengaturan_ai.get("penyedia", "none")
        info = PENYEDIA.get(self.id, PENYEDIA["none"])
        self.info = info
        self.key = (pengaturan_ai.get("api_key", {}) or {}).get(self.id, "").strip()
        self.model = ((pengaturan_ai.get("model", {}) or {}).get(self.id) or info["model"]).strip()
        alamat_mentah = ((pengaturan_ai.get("alamat", {}) or {}).get(self.id) or info["alamat"]).strip()
        self.alamat = normalisasi_alamat(alamat_mentah, self.id)
        self.batas_waktu = 120 if info["lokal"] else 60
        self._tidur = tidur

    @property
    def aktif(self) -> bool:
        return self.id != "none"

    def tanda(self) -> str:
        return f"{self.id}:{self.model}"

    def tanya(self, prompt: str, gambar: np.ndarray) -> str:
        return self.tanya_multi(prompt, [gambar])

    def tanya_teks(self, prompt: str) -> str:
        return self.tanya_multi(prompt, [])

    def tanya_multi(self, prompt: str, gambar_list: list[np.ndarray]) -> str:
        if not self.aktif:
            raise GalatAI("Penyedia AI belum dipilih")
        if self.info["key"] and not self.key:
            raise GalatAI("API key belum diisi")
        if not self.model:
            raise GalatAI("Nama model belum diisi")
        if not self.alamat:
            raise GalatAI("Alamat server AI belum diisi")
        encoded = [gambar_base64(g) for g in gambar_list]
        batas = max(self.batas_waktu, 120) if (len(gambar_list) > 1 or len(prompt) > 4000) else self.batas_waktu
        if self.id == "gemini":
            url = f"{self.alamat}/v1beta/interactions"
            if encoded:
                masukan: object = [{"type": "text", "text": prompt}] + [
                    {"type": "image", "mime_type": mime, "data": b} for mime, b in encoded
                ]
            else:
                masukan = prompt
            body = {
                "model": self.model,
                "store": False,
                "generation_config": {"temperature": 0},
                "input": masukan,
            }
            headers = {"x-goog-api-key": self.key, "Api-Revision": "2026-05-20"}
            r = _post(url, body, headers, batas, tidur=self._tidur)
            teks = _ekstrak_teks_gemini(r)
            if not teks:
                raise GalatAI("Jawaban Gemini tidak berisi teks")
            return teks
        if self.id == "ollama":
            url = f"{self.alamat}/api/chat"
            pesan = {"role": "user", "content": prompt}
            if encoded:
                pesan["images"] = [b for _, b in encoded]
            body = {"model": self.model, "stream": False, "options": {"temperature": 0}, "messages": [pesan]}
            r = _post(url, body, {}, batas, tidur=self._tidur)
            return (r.get("message", {}) or {}).get("content", "").strip()
        # OpenAI, Groq, LM Studio: format chat completions yang sama.
        url = f"{self.alamat}/chat/completions"
        if encoded:
            konten: object = [{"type": "text", "text": prompt}] + [
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b}"}} for mime, b in encoded
            ]
        else:
            konten = prompt
        body = {"model": self.model, "temperature": 0, "messages": [{"role": "user", "content": konten}]}
        headers = {"Authorization": f"Bearer {self.key}"} if self.key else {}
        r = _post(url, body, headers, batas, tidur=self._tidur)
        try:
            return (r["choices"][0]["message"]["content"] or "").strip()
        except (KeyError, IndexError, TypeError) as e:
            raise GalatAI("Jawaban AI tidak berisi teks") from e

    def tes(self) -> str:
        """Kirim gambar kecil berisi tulisan 'OK 12' untuk memeriksa koneksi."""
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
        teks, level = _urai_json_uraian(jawab)
        if not re.search(r"[A-Za-z0-9]", teks or ""):
            level = 0 if level is not None else None
        return {"teks": "" if teks == "-" else teks, "level": level, "model": self.tanda()}

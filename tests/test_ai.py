"""Uji menyeluruh modul AI: semua penyedia, normalisasi URL, retry 429, parsing JSON, dan alur mode Semua."""
from __future__ import annotations

import io
import json
import urllib.error
import urllib.request

import numpy as np
import pytest

from asisten_ljk import ai
from asisten_ljk import sintetis as si
from asisten_ljk.nilai import hitung
from asisten_ljk.proses import Penilai
from bantu import KUNCI_PG, pengaturan, scan_siswa, ujian_contoh


class _FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def _gambar_dummy():
    return np.full((40, 120), 255, np.uint8)


def test_normalisasi_url_lokal_dan_lmstudio():
    assert ai.normalisasi_alamat("localhost:11434", "ollama") == "http://localhost:11434"
    assert ai.normalisasi_alamat("http://localhost:1234", "lmstudio") == "http://localhost:1234/v1"
    assert ai.normalisasi_alamat("http://localhost:1234/v1/", "lmstudio") == "http://localhost:1234/v1"
    assert ai.normalisasi_alamat("https://generativelanguage.googleapis.com/", "gemini") == \
        "https://generativelanguage.googleapis.com"


def test_klien_gemini_interactions_api_dan_privasi(monkeypatch):
    terekam = {}

    def fake_urlopen(req, timeout=60):
        terekam["url"] = req.full_url
        terekam["headers"] = dict(req.header_items())
        terekam["body"] = json.loads(req.data.decode("utf-8"))
        return _FakeResp(json.dumps({
            "id": "v1_test",
            "status": "completed",
            "steps": [
                {"type": "thought", "content": [{"type": "thought", "summary": "thinking"}]},
                {"type": "model_output", "content": [{"type": "text", "text": "OK 12"}]},
            ],
        }).encode("utf-8"))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    klien = ai.KlienAI({"penyedia": "gemini", "api_key": {"gemini": "kunci-rahasia"}})
    assert klien.model == "gemini-4-hydrogen"
    hasil = klien.tes()
    assert hasil == "OK 12"
    assert terekam["url"] == "https://generativelanguage.googleapis.com/v1beta/interactions"
    assert terekam["body"]["store"] is False
    assert terekam["body"]["model"] == "gemini-4-hydrogen"
    assert terekam["body"]["input"][1]["type"] == "image"
    assert terekam["headers"].get("X-goog-api-key") == "kunci-rahasia"
    assert terekam["headers"].get("Api-revision") == "2026-05-20"
    assert ai._ekstrak_teks_gemini({"outputs": [{"type": "text", "text": "OK 12"}]}) == "OK 12"


def test_klien_ollama_openai_groq_lmstudio(monkeypatch):
    terakhir = {}

    def fake_urlopen(req, timeout=60):
        terakhir["url"] = req.full_url
        terakhir["body"] = json.loads(req.data.decode("utf-8"))
        if req.full_url.endswith("/api/chat"):
            return _FakeResp(json.dumps({"message": {"content": "bolotot"}}).encode("utf-8"))
        return _FakeResp(json.dumps({"choices": [{"message": {"content": "sapu nyere"}}]}).encode("utf-8"))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    k_oll = ai.KlienAI({"penyedia": "ollama", "alamat": {"ollama": "localhost:11434"}})
    assert k_oll.baca_isian(_gambar_dummy())["teks"] == "bolotot"
    assert terakhir["url"] == "http://localhost:11434/api/chat"

    k_lm = ai.KlienAI({"penyedia": "lmstudio", "alamat": {"lmstudio": "http://localhost:1234"},
                       "model": {"lmstudio": "qwen-vl"}})
    assert k_lm.baca_isian(_gambar_dummy())["teks"] == "sapu nyere"
    assert terakhir["url"] == "http://localhost:1234/v1/chat/completions"

    k_oai = ai.KlienAI({"penyedia": "openai", "api_key": {"openai": "sk-test"}})
    assert k_oai.baca_isian(_gambar_dummy())["teks"] == "sapu nyere"
    assert terakhir["url"] == "https://api.openai.com/v1/chat/completions"

    k_groq = ai.KlienAI({"penyedia": "groq", "api_key": {"groq": "gsk-test"}})
    assert k_groq.baca_isian(_gambar_dummy())["teks"] == "sapu nyere"
    assert terakhir["url"] == "https://api.groq.com/openai/v1/chat/completions"


def test_retry_429_dan_penanganan_galat(monkeypatch):
    percobaan = {"n": 0}
    jeda_tercatat = []

    def fake_429_lalu_ok(req, timeout=60):
        percobaan["n"] += 1
        if percobaan["n"] == 1:
            raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {"Retry-After": "1"}, io.BytesIO(b""))
        return _FakeResp(json.dumps({"choices": [{"message": {"content": "berhasil"}}]}).encode("utf-8"))

    monkeypatch.setattr(urllib.request, "urlopen", fake_429_lalu_ok)
    k = ai.KlienAI({"penyedia": "openai", "api_key": {"openai": "sk-test"}}, tidur=jeda_tercatat.append)
    assert k.baca_isian(_gambar_dummy())["teks"] == "berhasil"
    assert percobaan["n"] == 2
    assert jeda_tercatat == [1.0]

    # Respons bukan JSON (HTML error page)
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=60: _FakeResp(b"<html>502</html>"))
    with pytest.raises(ai.GalatAI, match="bukan JSON"):
        k.baca_isian(_gambar_dummy())

    # HTTP 401
    def fake_401(req, timeout=60):
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, io.BytesIO(b""))

    monkeypatch.setattr(urllib.request, "urlopen", fake_401)
    with pytest.raises(ai.GalatAI, match="API key ditolak"):
        k.baca_isian(_gambar_dummy())

    # URLError tanpa crash IndexError
    def fake_offline(req, timeout=60):
        raise urllib.error.URLError("offline")

    monkeypatch.setattr(urllib.request, "urlopen", fake_offline)
    with pytest.raises(ai.GalatAI, match="Tidak bisa terhubung"):
        k.baca_isian(_gambar_dummy())

    # HTTP 503 sibuk sementara -> otomatis coba ulang, lalu pesan ramah bila tetap 503
    jeda_503 = []
    k503 = ai.KlienAI({"penyedia": "gemini", "api_key": {"gemini": "kunci"}}, tidur=jeda_503.append)

    def fake_503(req, timeout=60):
        raise urllib.error.HTTPError(req.full_url, 503, "Service Unavailable", {}, io.BytesIO(b""))

    monkeypatch.setattr(urllib.request, "urlopen", fake_503)
    with pytest.raises(ai.GalatAI, match="sibuk sementara"):
        k503.baca_isian(_gambar_dummy())
    assert len(jeda_503) == 2


def test_parsing_json_uraian_beragam_format(monkeypatch):
    k = ai.KlienAI({"penyedia": "ollama"})

    # 1. Markdown fenced JSON + teks komentar di luar
    monkeypatch.setattr(k, "tanya", lambda p, g: 'Hasil:\n```json\n{"tulisan": "hormat ka kolot", "level": 2}\n```')
    r1 = k.baca_uraian(_gambar_dummy(), "2 contoh sikap baik")
    assert r1["teks"] == "hormat ka kolot" and r1["level"] == 2

    # 2. Level bertipe float/string
    monkeypatch.setattr(k, "tanya", lambda p, g: '{"tulisan": "satu contoh", "level": "1"}')
    r2 = k.baca_uraian(_gambar_dummy(), "2 contoh")
    assert r2["level"] == 1

    # 3. Tulisan kosong "-" dipaksa level 0
    monkeypatch.setattr(k, "tanya", lambda p, g: '{"tulisan": "-", "level": 1}')
    r3 = k.baca_uraian(_gambar_dummy(), "pedoman")
    assert r3["teks"] == "" and r3["level"] == 0

    # 4. Pedoman kosong hanya menyalin tanpa level
    monkeypatch.setattr(k, "tanya", lambda p, g: "tulisan siswa")
    r4 = k.baca_uraian(_gambar_dummy(), "")
    assert r4["teks"] == "tulisan siswa" and r4["level"] is None


def test_alur_penilaian_mode_semua_dengan_ai_mock(tmp_path):
    peng = pengaturan(tmp_path)
    u = ujian_contoh(peng)
    u.set_meta("mode", "semua")
    kunci = u.kunci()
    kunci["isian"]["21"] = "bolotot"
    kunci["uraian"] = {str(n): "Minimal 2 alasan benar" for n in range(31, 36)}
    u.simpan_kunci(kunci)

    scan = tmp_path / "scanner"
    scan.mkdir()
    kunci_pg = KUNCI_PG + "B"
    isi = si.IsiSiswa(
        absen=7,
        pg={i + 1: kunci_pg[i] for i in range(20)},
        isian={n: "bolotod" if n == 21 else "jawab" for n in range(21, 31)},
        uraian={n: "karena baik dan sopan" for n in range(31, 36)},
    )
    berkas = scan_siswa(u, isi, scan, "s7", seed=11)

    class _MockKlien:
        aktif = True
        info = {"nama": "Mock AI"}

        def tanda(self):
            return "mock:v1"

        def baca_isian(self, g):
            return {"teks": "jawab", "model": self.tanda()}

        def baca_uraian(self, g, pedoman):
            return {"teks": "karena baik dan sopan", "level": 2, "model": self.tanda()}

    pen = Penilai(peng)
    imp = pen.impor(berkas)
    assert imp.terbaca == 2
    u_fresh = pen.ujian_dari_id(u.ujian_id)
    galat = pen.baca_ai(u_fresh, _MockKlien())
    assert galat == 0
    rk = hitung(u_fresh)
    hs = rk.siswa[7]
    assert hs.skor["pg"] == pytest.approx(30.0)
    assert hs.skor["isian"] == pytest.approx(18.0)  # 9 benar (21 'jawab' vs kunci 'bolotot' salah -> masuk Periksa)
    assert hs.skor["uraian"] == pytest.approx(50.0)
    # Uraian selalu ditinjau guru + isian 21 ragu masuk antrean Periksa jawaban
    assert any(c.jenis == "isian" and c.nomor == 21 for c in rk.cek)
    assert sum(1 for c in rk.cek if c.jenis == "uraian") == 5
    pen.tutup()

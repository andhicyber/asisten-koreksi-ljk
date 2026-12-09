"""buang_widget: widget yang dibuang tidak boleh dihapus GC sebelum deleteLater() diproses (cegah crash Qt)."""
from __future__ import annotations

import gc
import os

import pytest
import shiboken6
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QPushButton, QVBoxLayout, QWidget


@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


def test_widget_dibuang_bertahan_sampai_deletelater(qapp):
    from asisten_ljk.ui.gaya import _MENUNGGU_HAPUS, buang_widget

    induk = QWidget()
    lay = QVBoxLayout(induk)
    kartu = QWidget()
    QVBoxLayout(kartu).addWidget(QPushButton("Lanjut ke kasus berikutnya"))
    lay.addWidget(kartu)
    tombol = kartu.findChildren(QPushButton)[0]
    # Siklus rujukan seperti di halaman validasi (lambda memegang kartu).
    tombol.clicked.connect(lambda _=False, k=kartu: None)
    penanda = shiboken6.getCppPointer(tombol)[0]

    buang_widget(lay.takeAt(0).widget())
    del kartu
    gc.collect()
    # Masih hidup: tombol yang sedang diklik tidak boleh terhapus di tengah penanganan sinyal.
    assert shiboken6.isValid(tombol)
    assert shiboken6.getCppPointer(tombol)[0] == penanda
    assert lay.count() == 0

    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    assert not shiboken6.isValid(tombol)
    assert not _MENUNGGU_HAPUS

from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QFrame, QProgressBar, QMessageBox, QDialog, QTextEdit
from PySide6.QtCore import Qt, QTimer
from typing import List
from datetime import datetime

from ..ui_helpers import make_label, make_btn, pill, scroll_area, empty_state, sep
from ..download_manager import download_manager, DLItem
from ..utils import fmt_bytes, fmt_elapsed
from ..themes import T

class QueuePage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._build()
        download_manager.updated.connect(self._mark_dirty)
        self._dirty = False
        self._last_snapshot = ""
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._maybe_refresh)
        self._timer.start(900)

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 25, 30, 20)
        layout.setSpacing(16)

        hdr = QHBoxLayout()
        hdr.addWidget(make_label("Download Queue", "page_title"))
        hdr.addStretch()
        self.stats_lbl = make_label("", color=T("text2"))
        hdr.addWidget(self.stats_lbl)
        layout.addLayout(hdr)

        btn_row = QHBoxLayout()
        for txt, obj, cb in [
            ("Clear Completed", "btn_secondary", download_manager.clear_completed),
            ("Retry Failed  (Ctrl+R)", "btn_secondary", download_manager.retry_failed),
            ("Cancel All  (Ctrl+Shift+C)", "btn_danger", self._confirm_cancel),
        ]:
            b = make_btn(txt, obj, callback=cb)
            b.setFixedHeight(36)
            btn_row.addWidget(b)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        self.list_container = QWidget()
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setSpacing(8)
        self.list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.addWidget(scroll_area(self.list_container))

    def _confirm_cancel(self):
        st = download_manager.stats()
        if st["active"] == 0 and st["pending"] == 0:
            return
        if QMessageBox.question(
                self, "Cancel All",
                f"Cancel {st['active']} active and {st['pending']} pending downloads?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        ) == QMessageBox.StandardButton.Yes:
            download_manager.cancel_all()

    def _mark_dirty(self):
        self._dirty = True

    def _maybe_refresh(self):
        items = download_manager.get_all()
        snapshot = "|".join(
            f"{i.id}:{i.status}:{int(i.progress)}:{i.speed}"
            for i in items
        )
        if snapshot == self._last_snapshot and not self._dirty:
            return
        self._last_snapshot = snapshot
        self._dirty = False
        self._rebuild(items)

    def refresh(self):
        self._dirty = True
        items = download_manager.get_all()
        self._last_snapshot = ""
        self._rebuild(items)

    def _rebuild(self, items: List[DLItem]):
        while self.list_layout.count():
            it = self.list_layout.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

        st = download_manager.stats()
        self.stats_lbl.setText(
            f"Active: {st['active']}  ·  Pending: {st['pending']}  ·  "
            f"Done: {st['completed']}  ·  Failed: {st['failed']}")

        if not items:
            self.list_layout.addWidget(
                empty_state("↓", "Queue is empty",
                            "Downloaded files appear here once you start a download"))
            return

        for item in items:
            self.list_layout.addWidget(self._make_card(item))

    def _make_card(self, item: DLItem) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        main = QVBoxLayout(card)
        main.setContentsMargins(16, 12, 16, 12)
        main.setSpacing(8)

        top = QHBoxLayout()
        title = item.title[:60] + ("…" if len(item.title) > 60 else "")
        top.addWidget(make_label(title, bold=True))
        top.addStretch()

        status_styles = {
            "pending":     ("QUEUED",      "info"),
            "downloading": ("DOWNLOADING", "warning"),
            "processing":  ("POST-PROCESSING", "warning"),
            "completed":   ("COMPLETED",   "success"),
            "failed":      ("FAILED",      "error"),
            "cancelled":   ("CANCELLED",   "error"),
        }
        status_text, pill_style = status_styles.get(item.status, (item.status.upper(), "info"))
        top.addWidget(pill(status_text, pill_style))

        if item.is_playlist:
            top.addWidget(pill(
                f"PLAYLIST {item.playlist_index}/{item.playlist_total}"
                if item.playlist_total else "PLAYLIST", "playlist"))

        if item.status in ("downloading", "pending"):
            cancel_btn = make_btn("✕", "btn_icon",
                                  callback=lambda _, i=item: download_manager.cancel(i.id))
            cancel_btn.setFixedSize(28, 28)
            top.addWidget(cancel_btn)

        main.addLayout(top)

        if item.status in ("downloading", "processing"):
            pb = QProgressBar()
            pb.setValue(int(item.progress))
            pb.setFixedHeight(6)
            main.addWidget(pb)

            info_row = QHBoxLayout()
            info_row.addWidget(make_label(f"{item.progress:.1f}%", color=T("text1")))

            if item.status == "processing":
                elapsed_str = ""
                if item.processing_started_at:
                    secs = (datetime.now() - item.processing_started_at).total_seconds()
                    elapsed_str = f"  ({fmt_elapsed(secs)})"
                info_row.addWidget(make_label(
                    f"⟳ Post-processing{elapsed_str}…", color=T("warning")))
            else:
                if item.speed:
                    info_row.addWidget(make_label(item.speed, color=T("info")))
                if item.eta:
                    info_row.addWidget(make_label(f"ETA {item.eta}", color=T("text2")))
            if item.filesize:
                info_row.addWidget(make_label(fmt_bytes(item.filesize), color=T("text2")))
            info_row.addStretch()
            main.addLayout(info_row)

        elif item.status == "completed":
            info_row = QHBoxLayout()
            if item.filesize:
                info_row.addWidget(make_label(f"✓ Saved  {fmt_bytes(item.filesize)}", color=T("success")))
            cfg = item.config
            info_row.addWidget(make_label(
                f"{cfg.get('type','').upper()}  {cfg.get('quality','')}  {cfg.get('format','').upper()}",
                color=T("text2")))
            info_row.addStretch()
            main.addLayout(info_row)

        elif item.status in ("failed", "cancelled"):
            err_row = QHBoxLayout()
            err_lbl = make_label(item.error[:100], color=T("error"))
            err_lbl.setWordWrap(True)
            err_row.addWidget(err_lbl)
            err_row.addStretch()
            if item.error:
                detail_btn = make_btn("Details", "btn_secondary",
                                      callback=lambda _, i=item: self._show_error_detail(i))
                detail_btn.setFixedHeight(28)
                detail_btn.setFixedWidth(70)
                err_row.addWidget(detail_btn)
            main.addLayout(err_row)

        return card

    def _show_error_detail(self, item: DLItem):
        dlg = QDialog(self)
        dlg.setWindowTitle("Download Error")
        dlg.setMinimumWidth(480)
        lay = QVBoxLayout(dlg)
        lay.addWidget(make_label(item.title or item.url, bold=True))
        lay.addWidget(sep())
        txt = QTextEdit()
        txt.setPlainText(item.error or "No details.")
        txt.setReadOnly(True)
        txt.setFixedHeight(160)
        lay.addWidget(txt)
        hint = make_label(
            "Hint: make sure FFmpeg is installed and in your PATH for "
            "merging and thumbnail embedding.", color=T("text3"))
        hint.setWordWrap(True)
        lay.addWidget(hint)
        close = make_btn("Close", "btn_secondary", callback=dlg.accept)
        close.setFixedHeight(36)
        lay.addWidget(close)
        dlg.exec()

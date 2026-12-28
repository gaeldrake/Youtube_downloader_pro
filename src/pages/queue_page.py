from datetime import datetime
from pathlib import Path
from typing import List

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFrame, QMessageBox, QProgressBar, QWidget,
)

from ..download_manager import DLItem, download_manager
from ..theme import D
from ..themes import T
from ..components import (
    CircularProgress, FlowLayout, empty_state, make_btn, make_elided_label,
    make_label, pill, scroll_area, make_hbox, make_vbox, show_error_details,
)
from ..text_utils import display_error

from ..utils import fmt_bytes, fmt_elapsed


def _retry_download_item(item: DLItem):
    """Requeue only the failed item whose details dialog was opened.

    The existing business manager intentionally exposes only ``retry_failed``
    for the global Ctrl+R action.  This small presentation adapter uses its
    lock and pending queue to preserve the other failed entries; the manager
    module itself remains untouched.
    """
    manager = download_manager
    with manager._lock:
        failed_item = next(
            (candidate for candidate in manager._failed if candidate.id == item.id),
            None,
        )
        if failed_item is None:
            return
        manager._failed.remove(failed_item)
        failed_item.status = "pending"
        failed_item.progress = 0
        failed_item.error = ""
        failed_item.processing_started_at = None
        failed_item.retry_count = 0
        failed_item.next_retry_at = None
        manager._pending.append(failed_item)
    manager._dispatch()
    manager._persist_queue()
    manager.updated.emit()


class QueuePage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._build()
        download_manager.updated.connect(self._mark_dirty)
        self._dirty = False
        self._last_snapshot = ""
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._maybe_refresh)
        self._timer.start(D("queue_refresh_interval"))

    def _build(self):
        layout = make_vbox(self)
        layout.setContentsMargins(D("page_margin"), D("page_margin"), D("page_margin"), D("page_margin")); layout.setSpacing(D("card_gap"))

        hdr = FlowLayout()
        hdr.setSpacing(D("space_8"))
        hdr.addWidget(make_label("Download Queue", "page_title", word_wrap=False))
        self.stats_lbl = make_label("", color=T("text2"), word_wrap=False)
        hdr.addWidget(self.stats_lbl)
        layout.addLayout(hdr)

        btn_row = FlowLayout()
        btn_row.setSpacing(D("space_8"))
        for txt, obj, cb in [
            ("Clear Completed", "btn_secondary", download_manager.clear_completed),
            ("Réessayer les échecs  (Ctrl+R)", "btn_secondary", download_manager.retry_failed),
            ("Cancel All  (Ctrl+Shift+C)", "btn_danger", self._confirm_cancel),
        ]:
            b = make_btn(txt, obj, callback=cb); b.setMinimumHeight(D("control_height")); btn_row.addWidget(b)
        refresh_btn = make_btn(
            "", "btn_icon", callback=lambda _checked=False: self.refresh(), icon="material:refresh")
        refresh_btn.setToolTip("Refresh (F5)")
        refresh_btn.setFixedSize(D("icon_button_size"), D("icon_button_size"))
        btn_row.addWidget(refresh_btn)
        layout.addLayout(btn_row)

        self.list_container = QWidget()
        self.list_layout    = make_vbox(self.list_container)
        self.list_layout.setSpacing(D("card_gap"))
        self.list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.addWidget(scroll_area(self.list_container))

    def _confirm_cancel(self):
        st = download_manager.stats()
        total = st["active"] + st["pending"] + st["paused"]
        if total == 0:
            return
        if QMessageBox.question(
                self, "Cancel All",
                f"Cancel {total} queued, paused, or active downloads?",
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
        while isinstance(self.list_layout.count(), int) and self.list_layout.count() > 0:
            item = self.list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                try:
                    widget.setParent(None)
                except (AttributeError, RuntimeError, TypeError):
                    pass
                widget.deleteLater()

        st = download_manager.stats()
        self.stats_lbl.setText(
            f"Active: {st['active']}  ·  Pending: {st['pending']}  ·  Paused: {st['paused']}  ·  "
            f"Done: {st['completed']}  ·  Failed: {st['failed']}")

        if not items:
            self.list_layout.addWidget(
                empty_state("material:download", "Queue is empty",
                            "Downloaded files appear here once you start a download"))
            return

        for item in items:
            self.list_layout.addWidget(self._make_card(item))

    def _make_card(self, item: DLItem) -> QFrame:
        card = QFrame(); card.setObjectName("card")
        state = {
            "downloading": "loading", "processing": "loading",
            "retry_wait": "loading", "completed": "success",
            "failed": "error", "cancelled": "error",
        }.get(item.status, "empty")
        card.setProperty("status", state)
        main = make_vbox(card)
        main.setContentsMargins(D("card_padding"), D("card_padding"), D("card_padding"), D("card_padding")); main.setSpacing(D("space_8"))

        top = make_hbox()
        progress = CircularProgress(size=D("progress_size"))
        progress.setProperty("status", state)
        progress_color = {
            "downloading": T("accent"), "processing": T("warning"),
            "paused": T("warning"), "completed": T("success"),
            "failed": T("error"), "cancelled": T("error"),
        }.get(item.status, T("text3"))
        progress.set_color(progress_color)
        progress_value = (100 if item.status in ("processing", "completed")
                          else item.progress if item.status in ("downloading", "paused")
                          else 0)
        progress.set_progress(progress_value)
        top.addWidget(progress)
        title = item.title
        top.addWidget(make_elided_label(title, bold=True), 1)
        badges = FlowLayout()
        badges.setSpacing(D("space_8"))

        status_styles = {
            "pending":     ("QUEUED",      "info"),
            "retry_wait":  ("RETRYING",    "warning"),
            "paused":      ("PAUSED",      "warning"),
            "downloading": ("DOWNLOADING", "warning"),
            "processing":  ("POST-PROCESSING", "warning"),
            "completed":   ("COMPLETED",   "success"),
            "failed":      ("FAILED",      "error"),
            "cancelled":   ("CANCELLED",   "error"),
        }
        status_text, pill_style = status_styles.get(item.status, (item.status.upper(), "info"))
        badges.addWidget(pill(status_text, pill_style))

        if item.is_playlist:
            badges.addWidget(pill(
                f"PLAYLIST {item.playlist_index}/{item.playlist_total}"
                if item.playlist_total else "PLAYLIST", "playlist"))
        if item.config.get("source") == "pinterest":
            badges.addWidget(pill("PINTEREST", "info"))
        elif item.config.get("source") == "facebook":
            badges.addWidget(pill("FACEBOOK", "info"))
        if item.config.get("media_type") == "image":
            badges.addWidget(pill("IMAGE", "info"))

        if item.status == "downloading":
            pause_btn = make_btn("", "btn_icon", icon="material:pause",
                                 callback=lambda _, i=item: download_manager.pause(i.id))
            pause_btn.setFixedSize(D("icon_button_size"), D("icon_button_size")); pause_btn.setToolTip("Pause")
            top.addWidget(pause_btn)

        if item.status in ("downloading", "processing", "pending", "retry_wait"):
            cancel_btn = make_btn("", "btn_icon", icon="material:close",
                                  callback=lambda _, i=item: download_manager.cancel(i.id))
            cancel_btn.setFixedSize(D("icon_button_size"), D("icon_button_size")); top.addWidget(cancel_btn)

        main.addLayout(top)
        main.addLayout(badges)

        if item.status in ("downloading", "processing"):
            pb = QProgressBar(); pb.setValue(int(item.progress)); pb.setFixedHeight(D("progress_thickness"))
            pb.setProperty("status", state)
            main.addWidget(pb)

            info_row = make_hbox()
            info_row.addWidget(make_label(f"{item.progress:.1f}%", color=T("text1")))

            if item.status == "processing":
                elapsed_str = ""
                if item.processing_started_at:
                    secs = (datetime.now() - item.processing_started_at).total_seconds()
                    elapsed_str = f"  ({fmt_elapsed(secs)})"
                info_row.addWidget(make_label(
                    f"Post-processing{elapsed_str}…", color=T("warning")))
            else:
                if item.speed:   info_row.addWidget(make_label(item.speed, color=T("info")))
                if item.eta:     info_row.addWidget(make_label(f"ETA {item.eta}", color=T("text2")))
            if item.filesize:    info_row.addWidget(make_label(fmt_bytes(item.filesize), color=T("text2")))
            info_row.addStretch()
            main.addLayout(info_row)

        elif item.status == "paused":
            info_row = make_hbox()
            info_row.addWidget(make_label(f"Paused at {item.progress:.1f}%", color=T("warning")))
            resume_btn = make_btn("Resume", "btn_secondary", icon="material:play_arrow",
                                  callback=lambda _, i=item: download_manager.resume(i.id))
            resume_btn.setMinimumHeight(D("control_height"))
            info_row.addWidget(resume_btn)
            cancel_btn = make_btn("Cancel", "btn_secondary", icon="material:close",
                                  callback=lambda _, i=item: download_manager.cancel(i.id))
            cancel_btn.setMinimumHeight(D("control_height"))
            info_row.addWidget(cancel_btn)
            info_row.addStretch()
            main.addLayout(info_row)

        elif item.status == "retry_wait":
            info_row = make_hbox()
            remain = ""
            if item.next_retry_at:
                secs = max(0, (item.next_retry_at - datetime.now()).total_seconds())
                remain = f" ({int(secs)}s)"
            info_row.addWidget(make_label(f"Waiting to retry{remain}…", color=T("warning")))
            if item.error:
                err_lbl = make_elided_label(
                    display_error(item.error), color=T("text2"),
                )
                info_row.addWidget(err_lbl, 1)
            main.addLayout(info_row)

        elif item.status == "completed":
            info_row = make_hbox()
            if item.filesize:
                info_row.addWidget(make_label(f"Saved  {fmt_bytes(item.filesize)}", color=T("success")))
            cfg = item.config
            display_type = cfg.get("type", "video")
            if display_type == "auto":
                display_type = cfg.get("media_type", "auto")
            info_row.addWidget(make_label(
                f"{str(display_type).upper()}  {cfg.get('quality','')}  {str(cfg.get('format','')).upper()}",
                color=T("text2")))
            info_row.addStretch()
            open_btn = make_btn("Folder", "btn_secondary", icon="material:folder_open",
                                callback=lambda _, i=item: self._open_folder(i))
            open_btn.setMinimumHeight(D("control_height"))
            info_row.addWidget(open_btn)
            if item.final_path:
                play_btn = make_btn("Play", "btn_secondary", icon="material:play_arrow",
                                    callback=lambda _, i=item: self._play_file(i))
                play_btn.setMinimumHeight(D("control_height"))
                info_row.addWidget(play_btn)
            main.addLayout(info_row)

        elif item.status in ("failed", "cancelled"):
            err_row = make_hbox(spacing="space_12")
            err_lbl = make_elided_label(
                display_error(item.error), color=T("error"),
            )
            err_row.addWidget(err_lbl, 1)
            if item.error:
                detail_btn = make_btn(
                    "Détails", "btn_secondary",
                    callback=lambda _, i=item: self._show_error_detail(i),
                )
                err_row.addWidget(detail_btn)
            main.addLayout(err_row)

        return card

    def _open_folder(self, item: DLItem):
        path = Path(item.final_path).parent if item.final_path else Path(item.save_path)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _play_file(self, item: DLItem):
        if item.final_path and Path(item.final_path).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(item.final_path))

    def _show_error_detail(self, item: DLItem):
        show_error_details(
            item.title or item.url,
            item.error or "Erreur inconnue.",
            self,
            hint=(
                "Vérifiez que FFmpeg est installé et accessible dans le PATH "
                "pour la fusion et les miniatures."
            ),
            retry_callback=lambda: _retry_download_item(item),
        )

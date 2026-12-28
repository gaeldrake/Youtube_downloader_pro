import threading
from typing import Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QInputDialog, QLineEdit, QMessageBox, QSizePolicy,
    QTextEdit, QWidget, QDialog,
)

from ..download_manager import download_manager
from ..instagram import download_instagram_profile
from ..link_queue import link_queue
from ..settings_history import history, instagram_settings, settings
from ..theme import D
from ..themes import T
from ..components import (
    make_btn, make_elided_label, make_label, make_line_edit,
    make_status_dot, make_status_message, make_hbox, make_vbox, scroll_area, set_color,
)
from ..text_utils import display_error


from ..utils import is_instagram_profile_url, validate_url


class StartPage(QWidget):
    open_float_requested = Signal()
    profile_finished = Signal(bool, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._url_entry: Optional[QLineEdit] = None
        self._profile_button = None
        self.profile_finished.connect(
            self._on_profile_finished, Qt.ConnectionType.QueuedConnection,
        )
        self._build()
        download_manager.updated.connect(
            self.refresh, Qt.ConnectionType.QueuedConnection,
        )

    def _build(self):
        outer = make_vbox(
            self,
            margins=("page_margin", "page_margin", "page_margin", "page_margin"),
            spacing="space_8",
        )
        # Keep the URL row compact; the recent downloads area below receives
        # the remaining vertical space.  Add and the counters keep their
        # content-based widths instead of forcing a second row.
        url_row = make_hbox(spacing="space_8")
        self._url_entry = make_line_edit(
            placeholder="Media URL",
            object_name="url_bar",
        )
        self._url_entry.setMinimumWidth(0)
        self._url_entry.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed,
        )
        self._url_entry.setToolTip("Paste a supported media URL")
        self._url_entry.returnPressed.connect(self._on_submit)
        url_row.addWidget(self._url_entry, 1)

        self._add_button = make_btn(
            "Add", "btn_primary", callback=self._on_submit,
        )
        self._add_button.setToolTip("Add link to queue")
        url_row.addWidget(self._add_button)

        self.stats_row = make_hbox(spacing="space_8")
        url_row.addLayout(self.stats_row)
        outer.addLayout(url_row)

        # Status remains available to the existing submit/profile helpers,
        # but an empty status does not consume vertical space.
        self.status_lbl = make_status_message(color=T("success"))
        self.status_lbl.hide()
        outer.addWidget(self.status_lbl)

        self.recent_title = make_label(
            "Recent downloads", "caption", word_wrap=False,
        )
        self.recent_title.setObjectName("recent_downloads_title")
        self.recent_title.setFixedHeight(D("history_title_height"))
        outer.addWidget(self.recent_title)

        self.recent_container = QWidget()
        self.recent_layout = make_vbox(self.recent_container, margins=0, spacing=4)
        self.recent_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.recent_scroll = scroll_area(self.recent_container)
        self.recent_scroll.setObjectName("start_scroll")
        self.recent_scroll.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding,
        )
        outer.addWidget(self.recent_scroll, 1)

        # These controls are hidden implementation details.  The Plus menu
        # opens dialogs/actions for them without putting them back on Start.
        self.batch_entry = QTextEdit(self)
        self.batch_entry.setObjectName("batch_edit")
        self.batch_entry.hide()
        self._profile_button = make_btn(
            "Instagram profile…", "btn_secondary", parent=self,
            callback=self._download_profile,
        )
        self._profile_button.hide()

        self.refresh()

    def show_batch_import_dialog(self):
        """Open batch import in a dialog, keeping Start to a single row."""
        dialog = QDialog(self)
        dialog.setWindowTitle("Batch import")
        dialog.setMinimumWidth(420)
        layout = make_vbox(
            dialog,
            margins=("page_margin", "page_margin", "page_margin", "page_margin"),
            spacing="space_8",
        )
        layout.addWidget(make_label("Paste one URL per line:", "body_text"))

        editor = QTextEdit()
        editor.setObjectName("batch_edit")
        editor.setPlaceholderText("Paste multiple URLs here, one per line…")
        editor.setMinimumHeight(140)
        editor.setPlainText(self.batch_entry.toPlainText())
        layout.addWidget(editor)

        buttons = make_hbox(spacing="space_8")
        import_btn = make_btn("Import .txt…", "btn_secondary")
        import_btn.clicked.connect(
            lambda _checked=False: self._import_batch_file()
        )
        buttons.addWidget(import_btn)
        buttons.addStretch()
        cancel_btn = make_btn("Cancel", "btn_secondary", callback=dialog.reject)
        add_btn = make_btn("Add", "btn_primary", callback=dialog.accept)
        buttons.addWidget(cancel_btn)
        buttons.addWidget(add_btn)
        layout.addLayout(buttons)

        previous_entry = self.batch_entry
        self.batch_entry = editor
        try:
            accepted = dialog.exec() == QDialog.DialogCode.Accepted
            if accepted:
                self._batch_add()
        finally:
            previous_entry.setPlainText(editor.toPlainText())
            self.batch_entry = previous_entry

    def focus_url(self):
        if self._url_entry:
            self._url_entry.setFocus()
            self._url_entry.selectAll()

    def _on_submit(self):
        url = self._url_entry.text().strip()
        if not url:
            self._set_status("Paste a supported media URL first.", T("warning"))
            return
        if is_instagram_profile_url(url):
            self._set_status("Profile URL: use “Instagram profile…” instead", T("info"))
            return
        if not validate_url(url):
            self._set_status(
                "Not a valid supported media URL — check the link and try again",
                T("warning"),
            )
            return
        result = link_queue.add(url)
        if result:
            self._set_status("Link added to queue — switch to Pending Links", T("success"))
            self._url_entry.clear()
        else:
            self._set_status("Already in queue — open Pending Links to review it", T("info"))

    def _record_profile_history(self, value: str, result=None, error: str = ""):
        try:
            history.add({
                "title": f"Instagram profile {value}",
                "url": value, "type": "video", "quality": "profile",
                "format": "", "status": "completed" if result is not None else "failed",
                "filesize": 0, "is_playlist": False, "source": "instagram",
                "media_type": "profile",
                "instagram_id": "", "instagram_kind": "profile",
                "instagram_username": (result or {}).get("username", ""),
                "duration": "", "final_path": (result or {}).get("output_dir", ""),
                "error": error,
            })
            self.refresh_recent()
        except Exception:
            # A history filesystem error must not hide the profile result.
            pass

    def _download_profile(self):
        if self._profile_button is not None and not self._profile_button.isEnabled():
            return
        value, accepted = QInputDialog.getText(
            self, "Instagram profile", "Username or public profile URL:",
        )
        if not accepted or not value.strip():
            return
        value = value.strip()
        output_dir = QFileDialog.getExistingDirectory(
            self, "Instagram profile output", settings.get("download_path"),
        )
        if not output_dir:
            return
        answer = QMessageBox.question(
            self, "Instagram profile",
            f"Download public videos from {value}? This may download many files.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        config = instagram_settings()
        config.update({
            "user_agent": settings.get("user_agent", ""),
            "proxy_url": settings.get("proxy_url", ""),
            "cookies_browser": settings.get("cookies_browser", ""),
            "cookie_file": settings.get("cookie_file", ""),
            "rate_limit_kbps": settings.get("rate_limit_kbps", 0),
        })
        self._profile_button.setEnabled(False)
        self._profile_button.setText("Downloading profile…")
        self._set_status("Downloading public Instagram videos…", T("info"))

        def worker():
            try:
                result = download_instagram_profile(value, output_dir, config=config)
                message = (
                    f"Downloaded {result.get('count', 0)} video(s) to "
                    f"{result.get('output_dir', output_dir)}"
                )
                self._record_profile_history(value, result=result)
                self.profile_finished.emit(True, message)
            except Exception as exc:
                self._record_profile_history(value, error=str(exc))
                self.profile_finished.emit(False, str(exc))

        threading.Thread(target=worker, daemon=True, name="instagram-profile").start()

    def _on_profile_finished(self, ok: bool, message: str):
        if self._profile_button is not None:
            self._profile_button.setEnabled(True)
            self._profile_button.setText("Instagram profile…")
        if ok:
            self._set_status(message, T("success"))
            QMessageBox.information(self, "Instagram profile", message)
        else:
            self._set_status(display_error(message), T("error"))
            QMessageBox.warning(self, "Instagram profile", display_error(message))

    def _batch_add(self):
        text = self.batch_entry.toPlainText()
        urls = [
            line.strip() for line in text.splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        media_urls = [u for u in urls if not is_instagram_profile_url(u)]
        skipped = len(urls) - len(media_urls)
        added = sum(1 for u in media_urls if validate_url(u) and link_queue.add(u))
        self.batch_entry.clear()
        suffix = f"; {skipped} profile URL(s) skipped" if skipped else ""
        self._set_status(f"Added {added} of {len(urls)} URLs{suffix}", T("success"))

    def _import_batch_file(self):
        filepath, _ = QFileDialog.getOpenFileName(
            self, "Import URLs", "", "Text files (*.txt);;All files (*)",
        )
        if not filepath:
            return
        try:
            with open(filepath, encoding="utf-8-sig") as handle:
                content = handle.read()
        except (OSError, UnicodeError) as exc:
            QMessageBox.warning(self, "Import URLs", f"Could not read the file:\n{exc}")
            return
        self.batch_entry.setPlainText(content)
        count = sum(
            1 for line in content.splitlines()
            if line.strip() and not line.strip().startswith("#")
        )
        self._set_status(f"Imported {count} URL(s) — click Add All URLs", T("info"))

    def _set_status(self, msg: str, color: str):
        self.status_lbl.setText(msg)
        self.status_lbl.setVisible(bool(msg))
        set_color(self.status_lbl, color)

        def clear_status():
            self.status_lbl.setText("")
            self.status_lbl.setVisible(False)

        QTimer.singleShot(D("status_message_duration_long"), clear_status)

    def refresh(self):
        """Refresh both the counters and the five most recent downloads."""
        self._refresh_stats()
        self.refresh_recent()

    def refresh_recent(self):
        while isinstance(self.recent_layout.count(), int) and self.recent_layout.count() > 0:
            item = self.recent_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                try:
                    widget.setParent(None)
                except AttributeError:
                    pass
                widget.deleteLater()

        entries = (history.get_all() or [])[:5]
        if not entries:
            label = make_label(
                "No downloads yet", "caption", color=T("text2"), word_wrap=False,
            )
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.recent_layout.addWidget(label)
            return
        for entry in entries:
            self.recent_layout.addWidget(self._make_recent_row(entry))

    def _make_recent_row(self, entry: dict) -> QFrame:
        card = QFrame()
        card.setObjectName("recent_download_row")
        card.setProperty("recent_download", True)
        card.setFixedHeight(40)
        row = make_hbox(
            card,
            margins=("space_8", "space_4", "space_8", "space_4"),
            spacing="space_8",
        )

        completed = entry.get("status") == "completed"
        row.addWidget(make_status_dot(T("success" if completed else "error")))
        info = QWidget()
        info_layout = make_vbox(info, margins=0, spacing=0)
        title_text = str(entry.get("title") or entry.get("url") or "Unknown")
        title = make_elided_label(title_text, bold=True)
        title.setFixedHeight(D("history_title_height"))
        title.setToolTip(title_text)
        info_layout.addWidget(title)

        status = str(entry.get("status") or "unknown").replace("_", " ").capitalize()
        timestamp = str(entry.get("timestamp") or "")[:16].replace("T", "  ")
        meta_text = status + (f"  ·  {timestamp}" if timestamp else "")
        meta = make_elided_label(
            meta_text, "caption", color=T("success" if completed else "error"),
        )
        meta.setFixedHeight(D("history_meta_height"))
        info_layout.addWidget(meta)
        row.addWidget(info, 1)
        card.setToolTip(title_text)
        return card

    def _refresh_stats(self):
        # Some headless Qt test doubles return a placeholder instead of an
        # integer from count().  Never let that value drive an infinite loop.
        while isinstance(self.stats_row.count(), int) and self.stats_row.count() > 0:
            item = self.stats_row.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                try:
                    widget.setParent(None)
                except AttributeError:
                    pass
                widget.deleteLater()
        st = history.stats()
        counters = []
        for label, value, color_key, tooltip in [
            ("total", str(st["total"]), "info", "Total downloads"),
            ("done", str(st["completed"]), "success", "Completed downloads"),
            ("failed", str(st["failed"]), "error", "Failed downloads"),
        ]:
            counter = make_label(
                f"{value} {label}", color=T(color_key), word_wrap=False,
            )
            counter.setObjectName("stat_counter")
            counter.setToolTip(f"{tooltip}: {value}")
            counter.setSizePolicy(
                QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed,
            )
            counter.setAlignment(Qt.AlignmentFlag.AlignCenter)
            counters.append(counter)
        if hasattr(self.stats_row, "set_items"):
            self.stats_row.set_items(counters)
        else:
            for counter in counters:
                self.stats_row.addWidget(counter)

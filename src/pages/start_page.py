import threading
from typing import Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QHBoxLayout, QInputDialog, QLineEdit, QMessageBox,
    QTextEdit, QVBoxLayout, QWidget,
)

from ..instagram import download_instagram_profile
from ..link_queue import link_queue
from ..settings_history import history, instagram_settings, settings
from ..themes import T
from ..ui_helpers import make_btn, make_label, pill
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

    def _build(self):
        outer = QVBoxLayout(self)
        outer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.setContentsMargins(60, 40, 60, 40)

        card = QFrame(); card.setObjectName("card"); card.setFixedWidth(520)
        c_layout = QVBoxLayout(card)
        c_layout.setSpacing(16); c_layout.setContentsMargins(32, 32, 32, 32)

        icon_lbl = make_label("▶", size=38, color=T("accent"))
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        c_layout.addWidget(icon_lbl)

        title = make_label("Quick Download", obj_name="page_title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        c_layout.addWidget(title)

        sub = make_label(
            "Open the floating download window to quickly paste and download media.\n"
            "YouTube, Pinterest, Facebook and Instagram media URLs are detected automatically.\n"
            "You can also paste a link here, drag-and-drop links, or use batch import.",
            color=T("text2"))
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter); sub.setWordWrap(True)
        c_layout.addWidget(sub)
        open_float_btn = make_btn(
            "Open Download Window", "btn_primary",
            callback=lambda _checked=False: self.open_float_requested.emit(),
        )
        open_float_btn.setFixedHeight(44)
        c_layout.addWidget(open_float_btn)
        self._profile_button = make_btn(
            "Instagram profile…", "btn_secondary",
            callback=self._download_profile,
        )
        self._profile_button.setFixedHeight(36)
        c_layout.addWidget(self._profile_button)
        c_layout.addSpacing(8)

        url_row = QHBoxLayout()
        self._url_entry = QLineEdit()
        self._url_entry.setObjectName("url_bar")
        self._url_entry.setPlaceholderText("YouTube, Pinterest, Facebook or Instagram media URL")
        self._url_entry.setFixedHeight(46)
        self._url_entry.returnPressed.connect(self._on_submit)
        url_row.addWidget(self._url_entry)

        add_btn = make_btn("Add", "btn_primary", callback=self._on_submit)
        add_btn.setFixedHeight(46); add_btn.setFixedWidth(80)
        url_row.addWidget(add_btn)
        c_layout.addLayout(url_row)

        self.status_lbl = make_label("", color=T("success"))
        self.status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        c_layout.addWidget(self.status_lbl)
        c_layout.addSpacing(8)

        shortcut_hint = make_label("Tip: press ? anywhere for keyboard shortcuts", color=T("text3"))
        shortcut_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        c_layout.addWidget(shortcut_hint)

        tips_row = QHBoxLayout()
        for tip in ["Video", "Playlist", "Pinterest", "Facebook", "Instagram", "Boards / Images"]:
            tips_row.addWidget(pill("✓ " + tip, "success"))
        c_layout.addLayout(tips_row)

        c_layout.addSpacing(12)
        batch_title = make_label("BATCH IMPORT", "section_label")
        c_layout.addWidget(batch_title)

        self.batch_entry = QTextEdit()
        self.batch_entry.setPlaceholderText("Paste multiple URLs here, one per line…")
        self.batch_entry.setMaximumHeight(100)
        self.batch_entry.setStyleSheet(f"""
            QTextEdit {{
                background: {T('bg3')}; border: 1.5px solid {T('border')};
                border-radius: 8px; padding: 8px; color: {T('text0')};
            }}
            QTextEdit:focus {{ border-color: {T('accent')}; }}
        """)
        c_layout.addWidget(self.batch_entry)
        batch_row = QHBoxLayout()
        batch_btn = make_btn("Add All URLs", "btn_secondary", callback=self._batch_add)
        import_btn = make_btn("Import .txt…", "btn_secondary", callback=self._import_batch_file)
        clear_btn = make_btn("Clear", "btn_icon", callback=lambda _checked=False: self.batch_entry.clear())
        batch_row.addWidget(batch_btn)
        batch_row.addWidget(import_btn)
        batch_row.addWidget(clear_btn)
        batch_row.addStretch()
        c_layout.addLayout(batch_row)

        outer.addWidget(card)

        self.stats_row = QHBoxLayout()
        self.stats_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addLayout(self.stats_row)
        self._refresh_stats()

    def focus_url(self):
        if self._url_entry:
            self._url_entry.setFocus()
            self._url_entry.selectAll()

    def _on_submit(self):
        url = self._url_entry.text().strip()
        if not url:
            return
        if is_instagram_profile_url(url):
            self._set_status("ℹ Profile URL: use “Instagram profile…” instead", T("info"))
            return
        if not validate_url(url):
            self._set_status("⚠ Not a valid supported media URL", T("warning"))
            return
        result = link_queue.add(url)
        if result:
            self._set_status("✓ Link added to queue — switch to Pending Links", T("success"))
            self._url_entry.clear()
        else:
            self._set_status("ℹ Already in queue", T("info"))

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
        except Exception:
            # A history filesystem error must not hide the profile result.
            pass

    def _download_profile(self):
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
            self._set_status("✓ " + message, T("success"))
            QMessageBox.information(self, "Instagram profile", message)
        else:
            self._set_status("⚠ " + message, T("error"))
            QMessageBox.warning(self, "Instagram profile", message)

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
        self._set_status(f"✓ Added {added} of {len(urls)} URLs{suffix}", T("success"))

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
        self.status_lbl.setStyleSheet(f"color: {color};")
        QTimer.singleShot(3000, lambda: self.status_lbl.setText(""))

    def _refresh_stats(self):
        while self.stats_row.count():
            item = self.stats_row.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        st = history.stats()
        for label, value, color_key in [
            ("Downloads", str(st["total"]),     "info"),
            ("Completed", str(st["completed"]), "success"),
            ("Failed",    str(st["failed"]),    "error"),
        ]:
            card = QFrame(); card.setObjectName("card")
            cl   = QVBoxLayout(card); cl.setContentsMargins(20, 12, 20, 12); cl.setSpacing(4)
            v = make_label(value, bold=True, size=20, color=T(color_key))
            v.setAlignment(Qt.AlignmentFlag.AlignCenter)
            k = make_label(label, color=T("text2"))
            k.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cl.addWidget(v); cl.addWidget(k)
            self.stats_row.addWidget(card)

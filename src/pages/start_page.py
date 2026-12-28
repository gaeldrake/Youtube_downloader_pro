import threading
from typing import Optional

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QFrame, QInputDialog, QLineEdit, QMessageBox,
    QSizePolicy, QTextEdit, QWidget, QDialog,
)

from ..download_manager import download_manager
from ..instagram import download_instagram_profile
from ..link_queue import link_queue
from ..main_ui import APP_NAME
from ..settings_history import history, instagram_settings, settings
from ..theme import D
from ..themes import T
from ..components import (
    make_btn, make_elided_label, make_label, make_line_edit, make_text_edit,
    make_status_dot, make_status_message, make_hbox, make_vbox, scroll_area, set_color,
    show_error_details,
)
from ..text_utils import display_error


from ..utils import is_instagram_profile_url, validate_url


class StartPage(QWidget):
    open_float_requested = Signal()
    history_requested = Signal()
    profile_finished = Signal(bool, str)
    profile_history_requested = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._url_entry: Optional[QLineEdit] = None
        self._profile_button = None
        self._mode = "standard"
        self.profile_finished.connect(
            self._on_profile_finished, Qt.ConnectionType.QueuedConnection,
        )
        self.profile_history_requested.connect(
            self._on_profile_history_requested, Qt.ConnectionType.QueuedConnection,
        )
        self._build()
        download_manager.updated.connect(
            self.refresh, Qt.ConnectionType.QueuedConnection,
        )

    def _build(self):
        # A scroll area keeps the complete 440 px home block usable at the
        # 720x480 minimum size and when dependency banners are visible.
        outer = make_vbox(self, margins=0, spacing=0)
        self.home_content = QWidget()
        self.home_content.setObjectName("home_content")
        content = make_vbox(
            self.home_content,
            margins=("page_margin", "space_12", "page_margin", "space_12"),
            spacing="space_8",
        )
        content.addStretch(1)

        card = QFrame()
        card.setObjectName("home_card")
        card.setFixedWidth(D("home_width"))
        card_layout = make_vbox(
            card,
            margins=(
                "home_card_padding", "home_card_padding",
                "home_card_padding", "home_card_padding",
            ),
            spacing="space_8",
        )
        self.title_label = make_label(
            APP_NAME, "page_title", word_wrap=False,
        )
        card_layout.addWidget(self.title_label)
        self.subtitle_label = make_label(
            "Collez un lien pour télécharger vos médias.",
            "page_subtitle", word_wrap=True,
        )
        card_layout.addWidget(self.subtitle_label)

        mode_row = make_hbox(spacing="space_8")
        self._standard_mode_button = make_btn(
            "Mode standard", "mode_button",
            callback=lambda _checked=False: self._set_mode("standard"),
        )
        self._batch_mode_button = make_btn(
            "Mode par lot", "mode_button",
            callback=lambda _checked=False: self._set_mode("batch"),
        )
        self._standard_mode_button.setCheckable(True)
        self._batch_mode_button.setCheckable(True)
        mode_row.addWidget(self._standard_mode_button)
        mode_row.addWidget(self._batch_mode_button)
        mode_row.addStretch()
        card_layout.addLayout(mode_row)

        self._url_entry = make_line_edit(
            placeholder="Collez l’URL d’une vidéo…",
            object_name="home_url",
        )
        self._url_entry.setMinimumWidth(0)
        self._url_entry.setFixedHeight(D("home_field_height"))
        self._url_entry.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed,
        )
        self._url_entry.setToolTip("Coller une URL prise en charge")
        self._url_entry.returnPressed.connect(self._on_submit)
        card_layout.addWidget(self._url_entry)

        # The existing batch editor is reused rather than introducing a second
        # import implementation.  It is visible only in batch mode.
        self.batch_entry = make_text_edit(
            self, placeholder="Une URL par ligne…", object_name="batch_edit",
        )
        self.batch_entry.setAcceptRichText(False)
        self.batch_entry.setFixedHeight(D("batch_editor_height"))
        self.batch_entry.hide()
        card_layout.addWidget(self.batch_entry)

        self._add_button = make_btn(
            "Télécharger", "home_download",
            callback=self._on_primary_action, icon="material:download",
        )
        self._add_button.setFixedHeight(D("home_field_height"))
        self._add_button.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed,
        )
        self._add_button.setToolTip("Ajouter le lien à la file de téléchargement")
        card_layout.addWidget(self._add_button)

        actions_row = make_hbox(spacing="space_8")
        self._paste_button = make_btn(
            "Coller", "home_action",
            callback=self._paste_from_clipboard, icon="material:content_paste",
        )
        self._history_button = make_btn(
            "Historique", "home_action",
            callback=self._open_history, icon="material:history",
        )
        for button in (self._paste_button, self._history_button):
            button.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed,
            )
            actions_row.addWidget(button, 1)
        card_layout.addLayout(actions_row)

        # Status remains available to the existing submit/profile helpers,
        # but an empty status does not consume vertical space.
        self.status_lbl = make_status_message(
            color=T("success"), icon="material:info"
        )
        self.status_lbl.setMaximumWidth(D("home_width"))
        self.status_lbl.hide()

        recent_header = make_hbox(spacing="space_8")
        self.recent_title = make_label(
            "Historique récent", "caption", word_wrap=False,
        )
        self.recent_title.setObjectName("recent_downloads_title")
        self.recent_title.setFixedHeight(D("history_title_height"))
        recent_header.addWidget(self.recent_title)
        self.stats_row = make_hbox(spacing="space_8")
        recent_header.addLayout(self.stats_row)
        recent_header.addStretch()
        card_layout.addLayout(recent_header)

        self.recent_container = QWidget()
        self.recent_layout = make_vbox(
            self.recent_container, margins=0, spacing="space_4"
        )
        self.recent_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.recent_scroll = scroll_area(self.recent_container)
        self.recent_scroll.setObjectName("start_scroll")
        self.recent_scroll.setMinimumHeight(D("recent_row_height"))
        self.recent_scroll.setMaximumHeight(D("recent_scroll_max_height"))
        self.recent_scroll.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding,
        )
        card_layout.addWidget(self.recent_scroll)

        content.addWidget(card, 0, Qt.AlignmentFlag.AlignHCenter)
        # Feedback belongs below the fixed-height card, not inside its layout;
        # a temporary status message therefore cannot push the card offscreen.
        content.addWidget(self.status_lbl, 0, Qt.AlignmentFlag.AlignHCenter)
        content.addStretch(1)
        self.home_scroll = scroll_area(self.home_content)
        self.home_scroll.setObjectName("home_scroll")
        outer.addWidget(self.home_scroll, 1)

        # The profile action remains available to the existing Tools/Plus
        # menu without adding another decorative control to the home card.
        self._profile_button = make_btn(
            "Instagram profile…", "btn_secondary", parent=self,
            callback=self._download_profile,
        )
        self._profile_button.hide()

        # Keep the action state and keyboard behavior tied to the visible
        # field.  The batch editor is a QTextEdit, while standard mode uses a
        # single-line QLineEdit.
        self._url_entry.textChanged.connect(self._update_action_state)
        self.batch_entry.textChanged.connect(self._update_action_state)
        self._url_entry.installEventFilter(self)
        self.batch_entry.installEventFilter(self)

        self._set_mode("standard")
        self.refresh()

    def _set_mode(self, mode: str):
        self._mode = "batch" if mode == "batch" else "standard"
        standard = self._mode == "standard"
        self._url_entry.setVisible(standard)
        self.batch_entry.setVisible(not standard)
        self._add_button.setText("Télécharger")
        self._add_button.setToolTip(
            "Ajouter le lien à la file de téléchargement" if standard
            else "Importer les URL du champ par lot"
        )
        for button, active in (
            (self._standard_mode_button, standard),
            (self._batch_mode_button, not standard),
        ):
            button.setObjectName("mode_button_active" if active else "mode_button")
            button.setChecked(active)
            button.style().unpolish(button)
            button.style().polish(button)
        if standard:
            self._url_entry.setFocus()
        else:
            self.batch_entry.setFocus()
        self._update_action_state()

    @staticmethod
    def _urls_from_text(text: str):
        """Return non-comment, non-empty lines in their original order."""
        return [
            line.strip() for line in text.splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]

    def _update_action_state(self, *_args):
        """Enable Télécharger only when the visible field has content."""
        button = getattr(self, "_add_button", None)
        if button is None:
            return
        if self._mode == "batch":
            has_content = bool(self._urls_from_text(self.batch_entry.toPlainText()))
        else:
            has_content = bool(self._url_entry.text().strip())
        button.setEnabled(has_content)

    def eventFilter(self, watched, event):
        """Handle Ctrl+Return and Ctrl+Enter in either Home field."""
        if watched in (self._url_entry, self.batch_entry):
            if event.type() == QEvent.Type.KeyPress:
                ctrl = event.modifiers() & Qt.KeyboardModifier.ControlModifier
                if ctrl and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                    if not event.isAutoRepeat() and self._add_button.isEnabled():
                        self._on_primary_action()
                    # Consume the shortcut even when disabled so it cannot
                    # insert an unexpected newline in the batch editor.
                    return True
        return super().eventFilter(watched, event)

    def _on_primary_action(self):
        if not self._add_button.isEnabled():
            return
        if self._mode == "batch":
            self._batch_add()
        else:
            self._on_submit()

    def _paste_from_clipboard(self):
        try:
            value = QApplication.clipboard().text().strip()
        except Exception:
            value = ""
        if not value:
            self._set_status("Le presse-papiers est vide.", T("warning"))
            return
        if self._mode == "batch":
            self.batch_entry.setPlainText(value)
            self.batch_entry.setFocus()
        else:
            self._url_entry.setText(value)
            self._url_entry.setFocus()
            self._url_entry.selectAll()

    def _open_history(self):
        self.history_requested.emit()

    def show_batch_import_dialog(self):
        """Open the existing batch-import dialog without changing its logic."""
        dialog = QDialog(self)
        dialog.setWindowTitle("Import par lot")
        dialog.setMinimumWidth(420)
        layout = make_vbox(
            dialog,
            margins=("page_margin", "page_margin", "page_margin", "page_margin"),
            spacing="space_8",
        )
        layout.addWidget(make_label("Collez une URL par ligne :", "body_text"))

        editor = QTextEdit()
        editor.setObjectName("batch_edit")
        editor.setPlaceholderText("Collez plusieurs URL ici, une par ligne…")
        editor.setMinimumHeight(140)
        editor.setPlainText(self.batch_entry.toPlainText())
        layout.addWidget(editor)

        buttons = make_hbox(spacing="space_8")
        import_btn = make_btn("Importer .txt…", "btn_secondary")
        import_btn.clicked.connect(
            lambda _checked=False: self._import_batch_file()
        )
        buttons.addWidget(import_btn)
        buttons.addStretch()
        cancel_btn = make_btn("Annuler", "btn_secondary", callback=dialog.reject)
        add_btn = make_btn("Ajouter", "btn_primary", callback=dialog.accept)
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
            self._update_action_state()

    def focus_url(self):
        if self._url_entry:
            self._url_entry.setFocus()
            self._url_entry.selectAll()

    def _on_submit(self):
        url = self._url_entry.text().strip()
        if not url:
            self._set_status("Collez d’abord une URL prise en charge.", T("warning"))
            return
        if is_instagram_profile_url(url):
            self._set_status("URL de profil : utilisez « Instagram profile… »", T("info"))
            return
        if not validate_url(url):
            self._set_status(
                "URL non prise en charge — vérifiez le lien et réessayez",
                T("warning"),
            )
            return
        result = link_queue.add(url)
        if result:
            self._set_status("Lien ajouté à la file — ouvrez En attente pour le vérifier", T("success"))
            self._url_entry.clear()
        else:
            self._set_status("Lien déjà dans la file — ouvrez En attente pour le vérifier", T("info"))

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
                self.profile_history_requested.emit({"url": value, "result": result})
                self.profile_finished.emit(True, message)
            except Exception as exc:
                self.profile_history_requested.emit({"url": value, "error": str(exc)})
                self.profile_finished.emit(False, str(exc))

        threading.Thread(target=worker, daemon=True, name="instagram-profile").start()

    def _on_profile_history_requested(self, payload):
        self._record_profile_history(payload["url"], **{
            key: payload[key] for key in ("result", "error") if key in payload
        })

    def _on_profile_finished(self, ok: bool, message: str):
        if self._profile_button is not None:
            self._profile_button.setEnabled(True)
            self._profile_button.setText("Instagram profile…")
        if ok:
            self._set_status(message, T("success"))
            QMessageBox.information(self, "Instagram profile", message)
        else:
            self._set_status(display_error(message), T("error"))
            show_error_details(
                "Profil Instagram", message, self,
                retry_callback=self._download_profile,
            )

    def _batch_add(self):
        text = self.batch_entry.toPlainText()
        raw_urls = self._urls_from_text(text)
        if not raw_urls:
            self._set_status("Collez au moins une URL dans le mode par lot.", T("warning"))
            self._update_action_state()
            return
        # Preserve the first occurrence and remove repeated lines before any
        # URL is sent to the queue.  LinkQueue still handles duplicates that
        # already exist in its own normalized identifiers.
        urls = list(dict.fromkeys(raw_urls))
        duplicates = len(raw_urls) - len(urls)
        media_urls = [u for u in urls if not is_instagram_profile_url(u)]
        skipped = len(urls) - len(media_urls)
        added = sum(1 for u in media_urls if validate_url(u) and link_queue.add(u))
        self.batch_entry.clear()
        self._update_action_state()
        suffix = f" ; {skipped} URL de profil ignorée(s)" if skipped else ""
        if duplicates:
            suffix += f" ; {duplicates} doublon(s) ignoré(s)"
        self._set_status(
            f"{added} URL(s) sur {len(urls)} ajoutée(s){suffix}", T("success")
        )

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
        self._set_status(f"{count} URL(s) importée(s) — cliquez sur Télécharger", T("info"))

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
        self._update_action_state()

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
                "Aucun téléchargement pour le moment", "caption",
                color=T("text2"), word_wrap=False,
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
        card.setFixedHeight(D("recent_row_height"))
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
            ("total", str(st["total"]), "info", "Total des téléchargements"),
            ("terminés", str(st["completed"]), "success", "Téléchargements terminés"),
            ("échoués", str(st["failed"]), "error", "Téléchargements échoués"),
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

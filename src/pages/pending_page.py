import uuid
from datetime import datetime
from typing import Dict

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QFrame, QPushButton, QWidget,
)

from ..dialogs.playlist_dialog import PlaylistDialog
from ..download_manager import DLItem, download_manager
from ..link_queue import LinkItem, LinkStatus, link_queue
from ..settings_history import config_for_link, settings
from ..theme import D
from ..themes import T
from ..components import (
    FlowLayout, empty_state, make_btn, make_elided_label, make_label, pill,
    scroll_area, make_hbox, make_vbox, make_status_dot, make_status_message,
    show_error_details,
)
from ..text_utils import display_error

from ..utils import (
    fmt_dur, fmt_elapsed, fmt_views, get_available_audio_languages, is_facebook_url,
    is_instagram_url, is_pinterest_url,
)


class PendingPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._build()
        link_queue.updated.connect(self.refresh)

    def _build(self):
        layout = make_vbox(self)
        layout.setContentsMargins(D("page_margin"), D("page_margin"), D("page_margin"), D("page_margin")); layout.setSpacing(D("card_gap"))

        hdr = FlowLayout()
        hdr.setSpacing(D("space_8"))
        hdr.addWidget(make_label("Pending Links", "page_title", word_wrap=False))
        self.counts_lbl = make_label("", color=T("text2"), word_wrap=False)
        hdr.addWidget(self.counts_lbl)
        layout.addLayout(hdr)

        tab_row = FlowLayout()
        tab_row.setSpacing(D("space_8"))
        self._current_tab = "available"
        self.tab_btns: Dict[str, QPushButton] = {}
        for tab_id, text in [("available","Available"),("processing","Processing"),("failed","Failed")]:
            btn = make_btn(text, "btn_secondary"); btn.setCheckable(True); btn.setMinimumHeight(D("control_height"))
            btn.clicked.connect(lambda _, t=tab_id: self._switch_tab(t))
            tab_row.addWidget(btn); self.tab_btns[tab_id] = btn

        self.dl_all_btn = make_btn("Download All  (Ctrl+D)", "btn_primary",
                                   callback=self._download_all, icon="material:download")
        self.dl_all_btn.setMinimumHeight(D("control_height")); tab_row.addWidget(self.dl_all_btn)

        retry_btn = make_btn("Réessayer tous  (Ctrl+R)", "btn_secondary",
                             callback=link_queue.retry_all_failed, icon="material:refresh")
        retry_btn.setMinimumHeight(D("control_height")); tab_row.addWidget(retry_btn)

        clear_btn = make_btn("Clear Tab", "btn_secondary", callback=self._clear_tab, icon="material:close")
        clear_btn.setMinimumHeight(D("control_height")); tab_row.addWidget(clear_btn)
        refresh_btn = make_btn(
            "", "btn_icon", callback=lambda _checked=False: self.refresh(), icon="material:refresh")
        refresh_btn.setToolTip("Refresh (F5)")
        refresh_btn.setFixedSize(D("icon_button_size"), D("icon_button_size")); tab_row.addWidget(refresh_btn)
        layout.addLayout(tab_row)

        self.list_container = QWidget()
        self.list_layout    = make_vbox(self.list_container)
        self.list_layout.setSpacing(D("card_gap"))
        self.list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.addWidget(scroll_area(self.list_container))

        self._switch_tab("available")

    def _switch_tab(self, tab_id: str):
        self._current_tab = tab_id
        for tid, btn in self.tab_btns.items():
            btn.setChecked(tid == tab_id)
            btn.setObjectName("btn_primary" if tid == tab_id else "btn_secondary")
            btn.style().unpolish(btn); btn.style().polish(btn)
        self.dl_all_btn.setVisible(tab_id == "available")
        self.refresh()

    def refresh(self):
        while isinstance(self.list_layout.count(), int) and self.list_layout.count() > 0:
            item = self.list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                # Hide immediately: deleteLater alone can leave an old empty
                # state visible while a refresh rebuilds in the same event turn.
                widget.hide()
                try:
                    widget.setParent(None)
                except (AttributeError, RuntimeError, TypeError):
                    pass
                widget.deleteLater()

        counts = link_queue.counts()
        self.counts_lbl.setText(
            f"Available: {counts['available']}   Processing: {counts['pending']}   Failed: {counts['failed']}")
        for tid, btn in self.tab_btns.items():
            n = {"available": counts["available"],
                 "processing": counts["pending"],
                 "failed":     counts["failed"]}[tid]
            btn.setText(f"{'Available' if tid=='available' else tid.capitalize()} ({n})")

        tab = self._current_tab
        if tab == "available":
            items = link_queue.get_available()
        elif tab == "processing":
            items = [i for i in link_queue.get_all()
                     if i.status in (LinkStatus.PENDING, LinkStatus.PROCESSING)]
        else:
            items = link_queue.get_failed()

        if not items:
            msgs = {
                "available":  ("material:list", "No media ready",
                               "Paste a supported media URL on the Start page to begin"),
                "processing": ("material:sync", "No links are being processed",
                               "Add a URL on the Start page"),
                "failed":     ("material:cancel", "No failed links",
                               "All links processed successfully"),
            }
            icon, title, sub = msgs[tab]
            self.list_layout.addWidget(empty_state(icon, title, sub))
            return

        for item in items:
            self.list_layout.addWidget(self._make_card(item))

    def _make_card(self, item: LinkItem) -> QFrame:
        card = QFrame(); card.setObjectName("card")
        card.setProperty("status", {
            LinkStatus.AVAILABLE: "success",
            LinkStatus.FAILED: "error",
            LinkStatus.PROCESSING: "loading",
            LinkStatus.PENDING: "empty",
        }.get(item.status, "empty"))
        row  = make_hbox(card)
        row.setContentsMargins(D("card_padding"), D("card_padding"), D("card_padding"), D("card_padding")); row.setSpacing(D("space_12"))

        dot_colors = {
            LinkStatus.PENDING:    T("text3"),
            LinkStatus.PROCESSING: T("warning"),
            LinkStatus.AVAILABLE:  T("success"),
            LinkStatus.FAILED:     T("error"),
        }
        dot = make_status_dot(
            dot_colors.get(item.status, T("text3")), large=True,
        )
        row.addWidget(dot)

        info = make_vbox(); info.setSpacing(D("space_4"))
        badges = FlowLayout()
        badges.setSpacing(D("space_8"))
        title = item.title or f"Fetching… ({item.video_id})"
        info.addWidget(make_elided_label(title, bold=True))

        meta_parts = []
        pinterest = is_pinterest_url(item.url)
        facebook = is_facebook_url(item.url)
        instagram = is_instagram_url(item.url)
        media_type = (item.video_info or {}).get("media_type", "")
        if item.is_playlist:
            meta_parts.append(
                f"Board — {item.playlist_count} pins" if pinterest
                else f"Playlist — {item.playlist_count} videos")
        if item.status == LinkStatus.AVAILABLE and not (item.is_playlist and pinterest):
            if media_type == "image":
                meta_parts.append("Image")
            elif pinterest:
                meta_parts.append("Pinterest video")
            elif facebook:
                meta_parts.append("Facebook video")
            elif instagram:
                kind = (item.video_info or {}).get("kind", "post")
                meta_parts.append(f"Instagram {kind}")
            if item.duration: meta_parts.append(fmt_dur(item.duration))
            if item.views:    meta_parts.append(f"{fmt_views(item.views)} views")
            if item.channel:  meta_parts.append(item.channel)
            langs = get_available_audio_languages(item.video_info)
            if langs:
                meta_parts.append(f"AUDIO: {', '.join(langs[:4])}")
        elif item.status == LinkStatus.FAILED:
            meta_parts.append("Download failed")
        elif item.status == LinkStatus.PROCESSING:
            elapsed = ""
            if item.started_at:
                secs    = (datetime.now() - item.started_at).total_seconds()
                elapsed = f" — {fmt_elapsed(secs)}"
            meta_parts.append(f"Fetching media info{elapsed}…")
        else:
            meta_parts.append("Waiting in queue…")

        meta_color = T("error") if item.status == LinkStatus.FAILED else T("text2")
        info.addWidget(make_label(" · ".join(meta_parts), color=meta_color))
        if item.status == LinkStatus.FAILED:
            info.addWidget(make_status_message(
                display_error(item.error), T("error"), icon="material:info",
            ))
        info.addLayout(badges)
        row.addLayout(info, 1)

        if item.is_playlist:
            badges.addWidget(pill("BOARD" if pinterest else "PLAYLIST", "playlist"))
        elif item.status == LinkStatus.AVAILABLE:
            label = ("IMAGE" if media_type == "image" else
                     "PINTEREST" if pinterest else "FACEBOOK" if facebook
                     else "INSTAGRAM" if instagram else "READY")
            badges.addWidget(pill(
                label, "info" if pinterest or facebook or instagram else "success",
            ))

        if item.status == LinkStatus.AVAILABLE:
            if item.is_playlist:
                dl_btn = make_btn("Select & Download", "btn_primary",
                                  callback=lambda _, i=item: self._open_playlist_dialog(i))
            else:
                dl_btn = make_btn("Download", "btn_primary",
                                  callback=lambda _, i=item: self._download_item(i))
            dl_btn.setMinimumHeight(D("control_height")); row.addWidget(dl_btn)

        if item.status == LinkStatus.FAILED:
            retry_btn = make_btn("Réessayer", "btn_secondary",
                                 callback=lambda _, i=item: link_queue.retry(i.video_id))
            retry_btn.setMinimumHeight(D("control_height")); row.addWidget(retry_btn)

            detail_btn = make_btn("Détails", "btn_secondary",
                                  callback=lambda _, i=item: self._show_error_detail(i))
            detail_btn.setMinimumHeight(D("control_height")); row.addWidget(detail_btn)

        rm_btn = make_btn("", "btn_icon", icon="material:close",
                          callback=lambda _, i=item: link_queue.remove(i.video_id))
        rm_btn.setFixedSize(D("icon_button_size"), D("icon_button_size")); rm_btn.setToolTip("Remove")
        row.addWidget(rm_btn)
        return card

    def _show_error_detail(self, item: LinkItem):
        show_error_details(
            item.title or item.url,
            item.error or "Erreur inconnue.",
            self,
            retry_callback=lambda: link_queue.retry(item.video_id),
        )

    def _download_item(self, item: LinkItem, config: dict = None):
        config = config_for_link(item, config)
        dl_item = DLItem(
            id=str(uuid.uuid4()), url=item.url, title=item.title,
            config=config, save_path=settings.get("download_path"),
            is_playlist=item.is_playlist,
        )
        download_manager.enqueue(dl_item)
        link_queue.remove(item.video_id)

    def _open_playlist_dialog(self, item: LinkItem):
        dlg = PlaylistDialog(item, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        cfg      = dlg.get_config()
        selected = cfg.pop("selected_indices", [])
        entries  = item.playlist_entries
        if not selected:
            return
        if is_pinterest_url(item.url):
            # A board is a collection of independent pins, not a single
            # yt-dlp playlist item.  Enqueue each selected pin separately.
            for idx in selected:
                if idx >= len(entries):
                    continue
                entry = entries[idx]
                url = entry.get("url", "")
                if not url:
                    continue
                sub = LinkItem(
                    url=url,
                    video_id=entry.get("id") or str(uuid.uuid4()),
                    status=LinkStatus.AVAILABLE,
                    title=entry.get("title", "Unknown"),
                    video_info=entry,
                )
                self._download_item(sub, cfg)
            link_queue.remove(item.video_id)
            return
        if len(selected) == len(entries) and not is_instagram_url(item.url):
            self._download_item(item, cfg)
        else:
            for idx in selected:
                if idx < len(entries):
                    entry = entries[idx]
                    url   = entry.get("url") or f"https://youtube.com/watch?v={entry.get('id','')}"
                    sub   = LinkItem(url=url,
                                     video_id=entry.get("id") or str(uuid.uuid4()),
                                     status=LinkStatus.AVAILABLE,
                                     title=entry.get("title","Unknown"),
                                     video_info=entry if is_instagram_url(url) else {})
                    self._download_item(sub, cfg)
            link_queue.remove(item.video_id)

    def _download_all(self):
        for item in link_queue.get_available():
            if item.is_playlist:
                self._open_playlist_dialog(item)
            else:
                self._download_item(item)

    def _clear_tab(self):
        if self._current_tab == "processing":
            # Processing includes both queued and actively fetching links.
            for status in (LinkStatus.PENDING, LinkStatus.PROCESSING):
                link_queue.clear_by_status(status)
            return
        mapping = {
            "available": LinkStatus.AVAILABLE,
            "failed":    LinkStatus.FAILED,
        }
        link_queue.clear_by_status(mapping[self._current_tab])

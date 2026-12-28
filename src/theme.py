"""Single source of truth for the application design system.

The module deliberately has no import-time Qt dependency: it can be used to
regenerate ``style.qss`` from a terminal as well as from the GUI.  Qt font and
icon loading helpers are lazy so command-line/CLI use keeps working without a
display server.

All colors, dimensions, typography, radii and effect values used by the new
component/view layer live here.  Screens should use :func:`D` for dimensions
and :func:`src.themes.T` for theme-aware colors.
"""

from __future__ import annotations

from pathlib import Path
from string import Template
from typing import Dict, Iterable, Optional


ROOT_DIR = Path(__file__).resolve().parent.parent
ASSET_DIR = ROOT_DIR / "assets"
FONT_DIR = ASSET_DIR / "fonts"
ICON_DIR = ASSET_DIR / "icons"
STYLESHEET_PATH = Path(__file__).resolve().with_name("style.qss")


# Exact palette supplied by the design review.  Keep semantic names as the
# canonical API; the bg*/text*/accent* aliases below are for old pages.
COLORS: Dict[str, str] = {
    "background": "#0B0D12",
    "surface": "#12151C",
    "card": "#181C25",
    "hover": "#202531",
    "border": "#262C38",
    "border_active": "#6C5CE7",
    "text": "#F2F4F8",
    "text_secondary": "#9AA3B2",
    "text_disabled": "#5A6272",
    "accent": "#6C5CE7",
    "accent_hover": "#7D6FF0",
    "accent_pressed": "#5A4BD1",
    "success": "#22C55E",
    "warning": "#F59E0B",
    "error": "#EF4444",
    # A dedicated, very dark red surface for FAILED badges.  It is intentionally
    # separate from ``surface`` so an error can never inherit a green/success
    # treatment through a shared pill rule.
    "error_subtle": "#2A1115",
    # Foregrounds are chosen from the supplied palette after contrast checks.
    "on_accent": "#FFFFFF",
    "on_accent_hover": "#0B0D12",
    "on_accent_pressed": "#FFFFFF",
    "on_status": "#0B0D12",
}


SPACING: Dict[str, int] = {
    "space_4": 4,
    "space_8": 8,
    "space_12": 12,
    "space_16": 16,
    "space_24": 24,
    "space_32": 32,
    "space_48": 48,
}


LAYOUT: Dict[str, int] = {
    **SPACING,
    "page_margin": 16,
    "page_margin_x": 16,
    "card_padding": 12,
    "card_padding_large": 12,
    "card_gap": 8,
    "field_gap": 8,
    "label_field_gap": 8,
    "content_max_width": 720,
    "settings_content_max_width": 560,
    "settings_label_width": 280,
    "settings_field_height": 32,
    "window_width": 760,
    "window_height": 520,
    "window_min_width": 680,
    "window_min_height": 460,
    "sidebar_width": 56,
    "sidebar_collapsed_width": 56,
    "topbar_height": 48,
    "dialog_width": 640,
    "dialog_height": 560,
    "dialog_min_width": 480,
    "dialog_min_height": 360,
    "toast_width": 280,
    "toast_height": 40,
    "float_width": 420,
    "float_options_width": 450,
    "float_batch_width": 432,
    "float_min_width": 360,
    "float_min_height": 240,
    "float_max_width": 560,
    "float_max_height": 900,
    "float_mini_width": 300,
    "float_mini_margin": 10,
    "float_mini_header_height": 28,
    "float_mini_control_height": 30,
    "float_mini_counter_height": 24,
    "float_mini_icon_size": 14,
    "float_mini_icon_button_size": 24,
    "float_mini_title_size": 11,
    "float_mini_text_size": 12,
    "float_mini_counter_text_size": 11,
    "control_height": 32,
    "control_padding_x": 12,
    "table_row_height": 48,
    "history_row_height": 48,
    "history_row_vertical_padding": 6,
    "history_title_height": 16,
    "history_meta_height": 14,
    "icon_small": 16,
    "icon_medium": 18,
    "radius_control": 8,
    "radius_card": 12,
    "radius_modal": 16,
    "radius_indicator": 4,
    "radius_switch": 10,
    "radius_progress": 4,
    "border_width": 1,
    "focus_width": 2,
    "scrollbar_width": 8,
    "progress_size": 32,
    "progress_thickness": 4,
    "grid_columns_wide": 3,
    "grid_columns_narrow": 1,
    "grid_breakpoint": 680,
    "status_dot": 8,
    "status_dot_large": 12,
    "icon_button_size": 32,
    "compact_field_width": 80,
    "narrow_field_width": 60,
    "browse_button_width": 96,
    "primary_action_width": 140,
    "save_button_width": 160,
    "shortcut_key_width": 120,
    "table_check_column_width": 40,
    "table_index_column_width": 48,
    "subtitle_list_height": 120,
    "health_dialog_width": 560,
    "health_dialog_height": 480,
    "health_dialog_min_width": 480,
    "health_dialog_min_height": 400,
    "batch_edit_min_height": 48,
    "batch_edit_max_height": 96,
    "modal_details_height": 160,
    "scroll_min_height": 160,
    "scroll_max_height": 480,
}


TYPOGRAPHY: Dict[str, int] = {
    "font_size_title": 18,
    "font_size_section": 18,
    "font_size_card": 13,
    "font_size_body": 13,
    "font_size_caption": 11,
    "font_size_metric": 18,
    "font_weight_regular": 400,
    "font_weight_medium": 500,
    "font_weight_semibold": 600,
    "font_weight_bold": 700,
}


EFFECTS: Dict[str, object] = {
    "font_family": "Inter Variable",
    "font_fallback": "Segoe UI",
    "font_family_qss": "'Inter Variable'",
    "font_files": (
        str(FONT_DIR / "InterVariable.ttf"),
    ),
    "icon_dir": str(ICON_DIR),
    "shadow_blur": 24,
    "shadow_offset": 8,
    "shadow_color": "rgba(0, 0, 0, 90)",
    "shadow_alpha": 90,
    "shadow_hover_blur": 24,
    "shadow_hover_alpha": 120,
    "animation_duration": 180,
    "animation_min_duration": 150,
    "animation_max_duration": 200,
    "animation_opacity": 0.98,
    "status_message_duration": 2500,
    "status_message_duration_long": 3000,
    "toast_duration": 1800,
    "tray_notification_duration": 4000,
    "tray_close_notification_duration": 3000,
    "clipboard_poll_interval": 800,
    "queue_refresh_interval": 900,
    "health_poll_interval": 100,
    "health_start_delay": 300,
    "auto_launch_delay": 1500,
    "next_item_delay": 50,
}


# Legacy palettes remain data, not screen-level styling.  They are kept for
# settings compatibility; all metrics and QSS are generated by this module.
LEGACY_PALETTES = {'midnight': {'name': 'Midnight',
              'bg0': '#080b12',
              'bg1': '#0d1117',
              'bg2': '#161b22',
              'bg3': '#21262d',
              'bg4': '#30363d',
              'accent': '#ff4757',
              'accent2': '#ff6b81',
              'accent_strong': '#ff4757',
              'accent_hover': '#ff6b81',
              'success': '#3fb950',
              'warning': '#d29922',
              'error': '#f85149',
              'info': '#58a6ff',
              'text0': '#f0f6fc',
              'text1': '#c9d1d9',
              'text2': '#8b949e',
              'text3': '#484f58',
              'border': '#30363d',
              'video': '#ff4757',
              'audio': '#58a6ff',
              'playlist': '#bc8cff'},
 'obsidian': {'name': 'Obsidian',
              'bg0': '#0a0a0a',
              'bg1': '#0d0d0d',
              'bg2': '#141414',
              'bg3': '#1a1a1a',
              'bg4': '#2a2a2a',
              'accent': '#e63946',
              'accent2': '#ff4757',
              'accent_strong': '#e63946',
              'accent_hover': '#ff4757',
              'success': '#00cc66',
              'warning': '#ffaa00',
              'error': '#ff3333',
              'info': '#4a90d9',
              'text0': '#ffffff',
              'text1': '#b3b3b3',
              'text2': '#666666',
              'text3': '#444444',
              'border': '#2a2a2a',
              'video': '#e63946',
              'audio': '#4a90d9',
              'playlist': '#a855f7'},
 'ocean': {'name': 'Ocean',
           'bg0': '#0a0f1e',
           'bg1': '#0f1829',
           'bg2': '#162035',
           'bg3': '#1e2d47',
           'bg4': '#263a5a',
           'accent': '#00b4d8',
           'accent2': '#48cae4',
           'accent_strong': '#00b4d8',
           'accent_hover': '#48cae4',
           'success': '#06d6a0',
           'warning': '#ffd166',
           'error': '#ef476f',
           'info': '#4cc9f0',
           'text0': '#e8f4fd',
           'text1': '#b8d4e8',
           'text2': '#7098ba',
           'text3': '#3d6080',
           'border': '#1e3a55',
           'video': '#00b4d8',
           'audio': '#06d6a0',
           'playlist': '#7b2d8b'},
 'dracula': {'name': 'Dracula',
             'bg0': '#191a21',
             'bg1': '#1e1f29',
             'bg2': '#282a36',
             'bg3': '#343746',
             'bg4': '#44475a',
             'accent': '#ff79c6',
             'accent2': '#ff92d0',
             'accent_strong': '#ff79c6',
             'accent_hover': '#ff92d0',
             'success': '#50fa7b',
             'warning': '#f1fa8c',
             'error': '#ff5555',
             'info': '#8be9fd',
             'text0': '#f8f8f2',
             'text1': '#e2e2dc',
             'text2': '#bd93f9',
             'text3': '#6272a4',
             'border': '#44475a',
             'video': '#ff79c6',
             'audio': '#8be9fd',
             'playlist': '#bd93f9'},
 'ash': {'name': 'Ash (Light)',
         'bg0': '#f8f9fa',
         'bg1': '#f1f3f4',
         'bg2': '#e8eaed',
         'bg3': '#dadce0',
         'bg4': '#bdc1c6',
         'accent': '#d93025',
         'accent2': '#ea4335',
         'accent_strong': '#d93025',
         'accent_hover': '#ea4335',
         'success': '#188038',
         'warning': '#e37400',
         'error': '#c5221f',
         'info': '#1a73e8',
         'text0': '#202124',
         'text1': '#3c4043',
         'text2': '#5f6368',
         'text3': '#9aa0a6',
         'border': '#dadce0',
         'video': '#d93025',
         'audio': '#1a73e8',
         'playlist': '#7627bb'}}


# Compatibility aliases used by the original pages.  The canonical semantic
# values above always win for the glass theme.
GLASS_THEME: Dict[str, object] = {
    "name": "Glass",
    **COLORS,
    **LAYOUT,
    **TYPOGRAPHY,
    **EFFECTS,
    "bg0": COLORS["background"],
    "bg1": COLORS["surface"],
    "bg2": COLORS["card"],
    "bg3": COLORS["hover"],
    "bg4": COLORS["border"],
    "text0": COLORS["text"],
    "text1": COLORS["text"],
    "text2": COLORS["text_secondary"],
    "text3": COLORS["text_secondary"],
    "accent2": COLORS["accent_hover"],
    "accent_strong": COLORS["accent"],
    "info": COLORS["text_secondary"],
    "video": COLORS["accent"],
    "audio": COLORS["accent_hover"],
    "playlist": COLORS["accent"],
    "bg5": COLORS["hover"],
    "border_active": COLORS["border_active"],
    "text_disabled": COLORS["text_disabled"],
    "text_secondary": COLORS["text_secondary"],
    "background": COLORS["background"],
    "surface": COLORS["surface"],
    "card": COLORS["card"],
    "hover": COLORS["hover"],
    "on_accent": COLORS["on_accent"],
    "on_accent_hover": COLORS["on_accent_hover"],
    "on_accent_pressed": COLORS["on_accent_pressed"],
    "on_status": COLORS["on_status"],
}


# A QSS template is kept here, rather than in individual screens, so the
# generated file and the Python tokens cannot drift apart.
_QSS_TEMPLATE = Template(r"""
QWidget {
    background: transparent;
    color: $text;
    font-family: $font_family_qss;
    font-size: ${font_size_body}px;
    font-weight: $font_weight_regular;
    selection-background-color: $accent;
    selection-color: $on_accent;
}
/* Only the main window owns the application-wide dark canvas.  In particular,
 * do not paint every QWidget: labels and layout containers must stay
 * transparent so cards and explicit surfaces retain their intended contrast. */
QMainWindow {
    background: $background;
    color: $text;
}
QDialog {
    background: $card;
    color: $text;
}
QLabel { background: transparent; color: $text; }
QFrame { background: transparent; border: none; }

#sidebar, #topbar {
    background: $surface;
    border: ${border_width}px solid $border;
}
#sidebar { border: none; border-right: ${border_width}px solid $border; }
#topbar { border: none; border-bottom: ${border_width}px solid $border; }
#card, #hero_card, #download_card, #float_win, #shortcut_overlay, #notification, #toast {
    background: $card;
    border: ${border_width}px solid $border;
    border-radius: ${radius_card}px;
}
#hero_card { border-color: $border_active; }
#modal_dialog {
    background: $card;
    border: ${border_width}px solid $border;
    border-radius: ${radius_modal}px;
}
#card:hover { border-color: $border_active; }
#hover_card:hover {
    background: $hover;
    border-color: $border_active;
}
#card:pressed, #hover_card:pressed { background: $surface; }
#card:focus, #hover_card:focus, #modal_dialog:focus {
    border: ${focus_width}px solid $border_active;
}
#card:disabled, #hover_card:disabled, #modal_dialog:disabled {
    background: $surface;
    color: $text_disabled;
    border-color: $border;
}
#modal_dialog:hover { border-color: $border_active; }
#modal_dialog:pressed { background: $surface; }
#separator {
    background: $border;
    border: none;
}
#quick_header {
    background: transparent;
    border-bottom: ${border_width}px solid $border;
}
/* The mini floating window has its own compact typography.  These rules
 * survive application-wide theme changes without shrinking other panels. */
#float_win #quick_header[compact_float="true"] #quick_header_title {
    font-size: ${float_mini_title_size}px;
}
#float_win #url_bar[compact_float="true"],
#float_win #auto_download_button[compact_float="true"] {
    font-size: ${float_mini_text_size}px;
}
#float_win #status_tab[compact_float="true"] {
    font-size: ${float_mini_counter_text_size}px;
}
#page_title, #logo_title {
    font-size: ${font_size_title}px;
    font-weight: $font_weight_bold;
}
#section_title, #section_label {
    font-size: ${font_size_section}px;
    font-weight: $font_weight_semibold;
}
#card_title { font-size: ${font_size_card}px; font-weight: $font_weight_semibold; }
#page_subtitle, #body_text { font-size: ${font_size_body}px; font-weight: $font_weight_regular; }
#caption, #logo_sub, #eyebrow_label { font-size: ${font_size_caption}px; font-weight: $font_weight_medium; }
#metric { font-size: ${font_size_metric}px; font-weight: $font_weight_bold; }
#metric_success { color: $success; }
#metric_warning { color: $warning; }
#metric_error { color: $error; }
#status_success, QLabel[status="success"] { color: $success; }
#status_warning, QLabel[status="warning"] { color: $warning; }
#status_error, QLabel[status="error"] { color: $error; }
#status_info, QLabel[status="info"] { color: $info; }
QLabel[status="text"] { color: $text; }
QLabel[status="secondary"] { color: $text_secondary; }
QLabel[status="disabled"] { color: $text_disabled; }
QLabel[status="accent"] { color: $text; }
QLabel[status="accent_hover"] { color: $text_secondary; }
#status_dot, #status_stripe {
    border: none;
    border-radius: ${radius_indicator}px;
}
#status_dot[status="success"], #status_stripe[status="success"] { background: $success; }
#status_dot[status="warning"], #status_stripe[status="warning"] { background: $warning; }
#status_dot[status="error"], #status_stripe[status="error"] { background: $error; }
#status_dot[status="accent"], #status_stripe[status="accent"] { background: $accent; }
#status_dot[status="info"], #status_stripe[status="info"] { background: $text_secondary; }
#status_dot[status="secondary"], #status_stripe[status="secondary"] { background: $text_secondary; }
#status_dot[status="disabled"], #status_stripe[status="disabled"] { background: $text_disabled; }

#nav_btn, #nav_btn_active {
    background: transparent;
    border: none;
    border-radius: ${radius_control}px;
    color: $text_secondary;
    text-align: left;
    padding: 0 ${control_padding_x}px;
    height: ${control_height}px;
    font-size: ${font_size_body}px;
    font-weight: $font_weight_medium;
}
#nav_btn:hover { background: $hover; color: $text; }
#nav_btn_active {
    background: $hover;
    border-left: ${focus_width}px solid $border_active;
    color: $text;
    font-weight: $font_weight_semibold;
    padding-left: ${control_padding_x}px;
}
#nav_btn:focus, #nav_btn_active:focus { border: ${focus_width}px solid $border_active; }
#nav_btn[collapsed="true"],
#nav_btn_active[collapsed="true"] {
    padding: 0;
    text-align: center;
}
#nav_btn_active[collapsed="true"] {
    border-left: none;
}

#status_tab {
    background: $surface;
    color: $text_secondary;
    border: ${border_width}px solid $border;
    border-radius: ${radius_control}px;
    padding: 0 ${control_padding_x}px;
    height: ${control_height}px;
    font-weight: $font_weight_semibold;
}
#status_tab:hover { background: $card; color: $text; border-color: $border_active; }
#status_tab:pressed { background: $card; }
#status_tab:focus { border: ${focus_width}px solid $border_active; }
#status_tab:disabled { color: $text_disabled; border-color: $border; }
#status_tab[active="true"] { background: $card; color: $text; }
#status_tab[status="success"] { color: $success; border-color: $success; }
#status_tab[status="warning"] { color: $warning; border-color: $warning; }
#status_tab[status="error"] { color: $error; border-color: $error; }
#status_tab[status="info"] { color: $info; border-color: $border_active; }
#auto_download_button {
    background: $surface;
    color: $text_secondary;
    border: ${border_width}px solid $border;
    border-radius: ${radius_control}px;
    padding: 0 ${control_padding_x}px;
    height: ${control_height}px;
    font-weight: $font_weight_semibold;
}
#auto_download_button:hover { background: $hover; border-color: $border_active; color: $text; }
#auto_download_button:pressed { background: $card; }
#auto_download_button:focus { border: ${focus_width}px solid $border_active; }
#auto_download_button:disabled { color: $text_disabled; border-color: $border; }
#auto_download_button[active="true"] { background: $accent; color: $on_accent; border-color: $accent; }
#auto_download_button[active="true"]:hover { background: $accent_hover; color: $on_accent_hover; }
#auto_download_button[active="true"]:pressed { background: $accent_pressed; color: $on_accent_pressed; }

QPushButton {
    background: $surface;
    color: $text;
    border: ${border_width}px solid $border;
    border-radius: ${radius_control}px;
    padding: 0 ${control_padding_x}px;
    height: ${control_height}px;
    font-size: ${font_size_body}px;
    font-weight: $font_weight_semibold;
}
QPushButton:hover { background: $hover; border-color: $border_active; color: $text; }
QPushButton:pressed { background: $card; }
QPushButton:focus { border: ${focus_width}px solid $border_active; }
QPushButton:disabled { background: $surface; color: $text_disabled; border-color: $border; }
#btn_primary {
    background: $accent;
    color: $on_accent;
    border: ${border_width}px solid $accent;
}
#btn_primary:hover { background: $accent_hover; border-color: $accent_hover; color: $on_accent_hover; }
#btn_primary:pressed { background: $accent_pressed; color: $on_accent_pressed; }
#btn_primary:disabled { background: $surface; color: $text_disabled; border-color: $border; }
#btn_secondary {
    background: $card;
    color: $text;
    border: ${border_width}px solid $border;
}
#btn_secondary:hover { background: $hover; border-color: $border_active; color: $text; }
#btn_secondary:pressed { background: $surface; }
#btn_secondary:disabled { background: $surface; color: $text_disabled; border-color: $border; }
#btn_ghost {
    background: transparent;
    color: $text_secondary;
    border: ${border_width}px solid transparent;
}
#btn_ghost:hover { background: $hover; color: $text; border-color: $border; }
#btn_ghost:pressed { background: $surface; }
#btn_ghost:disabled { color: $text_disabled; border-color: transparent; }
#btn_danger {
    background: transparent;
    color: $error;
    border: ${border_width}px solid $error;
}
#btn_danger:hover { background: $error; color: $on_status; border-color: $error; }
#btn_danger:pressed { background: $error; color: $on_status; }
#btn_danger:disabled { background: $surface; color: $text_disabled; border-color: $border; }
#btn_icon {
    background: transparent;
    color: $text_secondary;
    border: ${border_width}px solid transparent;
    border-radius: ${radius_control}px;
    padding: 0;
    width: ${control_height}px;
    height: ${control_height}px;
}
#btn_icon:hover { background: $hover; color: $text; }
#btn_icon:pressed { background: $surface; }
#btn_icon:disabled { color: $text_disabled; }
#btn_primary:focus, #btn_secondary:focus, #btn_ghost:focus, #btn_danger:focus, #btn_icon:focus {
    border: ${focus_width}px solid $border_active;
}

QLineEdit, QComboBox {
    background: $surface;
    color: $text;
    border: ${border_width}px solid $border;
    border-radius: ${radius_control}px;
    padding: 0 ${control_padding_x}px;
    height: ${control_height}px;
    font-size: ${font_size_body}px;
    font-weight: $font_weight_regular;
    selection-background-color: $accent;
    selection-color: $on_accent;
}
QTextEdit {
    background: $surface;
    color: $text;
    border: ${border_width}px solid $border;
    border-radius: ${radius_control}px;
    padding: ${space_12}px ${control_padding_x}px;
    font-size: ${font_size_body}px;
    font-weight: $font_weight_regular;
    selection-background-color: $accent;
    selection-color: $on_accent;
}
QLineEdit:hover, QTextEdit:hover, QComboBox:hover { border-color: $border_active; }
QLineEdit:pressed, QTextEdit:pressed, QComboBox:pressed { background: $card; border-color: $border_active; }
QLineEdit:focus, QTextEdit:focus, QComboBox:focus {
    border: ${focus_width}px solid $border_active;
    background: $card;
}
QLineEdit:disabled, QTextEdit:disabled, QComboBox:disabled {
    background: $surface;
    color: $text_disabled;
    border-color: $border;
}
QLineEdit::placeholder, QTextEdit::placeholder { color: $text_secondary; }
QComboBox::drop-down { border: none; width: ${control_height}px; }
QComboBox QAbstractItemView {
    background: $card;
    border: ${border_width}px solid $border;
    border-radius: ${radius_control}px;
    color: $text;
    selection-background-color: $accent;
    selection-color: $on_accent;
    padding: ${space_4}px;
}
QCheckBox, QRadioButton {
    color: $text;
    spacing: ${field_gap}px;
}
QCheckBox::indicator, QRadioButton::indicator {
    width: ${icon_medium}px;
    height: ${icon_medium}px;
    border: ${border_width}px solid $border;
    border-radius: ${radius_indicator}px;
    background: $surface;
}
QCheckBox::indicator:hover, QRadioButton::indicator:hover { border-color: $border_active; }
QCheckBox::indicator:pressed, QRadioButton::indicator:pressed { background: $hover; border-color: $border_active; }
QCheckBox::indicator:checked, QRadioButton::indicator:checked {
    background: $accent;
    border-color: $border_active;
}
QCheckBox:focus, QRadioButton:focus { color: $text; }
QCheckBox:focus::indicator, QRadioButton:focus::indicator { border-color: $border_active; }
QCheckBox:disabled, QRadioButton:disabled { color: $text_disabled; }
QCheckBox#switch::indicator {
    width: ${control_height}px;
    height: ${icon_medium}px;
    border-radius: ${radius_switch}px;
}
QCheckBox#switch::indicator:checked { background: $accent; }
QCheckBox#switch::indicator:hover { border-color: $border_active; }
QCheckBox#switch::indicator:pressed { background: $hover; }
QCheckBox#switch::indicator:disabled { background: $surface; border-color: $border; }

QScrollArea { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: ${scrollbar_width}px; border-radius: ${radius_progress}px; }
QScrollBar::handle:vertical { background: $border; border-radius: ${radius_progress}px; min-height: ${space_32}px; }
QScrollBar::handle:vertical:hover { background: $border_active; }
QScrollBar::handle:vertical:pressed { background: $accent; }
QScrollBar::handle:vertical:disabled { background: $text_disabled; }
QScrollBar:focus { border: ${focus_width}px solid $border_active; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: transparent; height: ${scrollbar_width}px; border-radius: ${radius_progress}px; }
QScrollBar::handle:horizontal { background: $border; border-radius: ${radius_progress}px; min-width: ${space_32}px; }
QScrollBar::handle:horizontal:hover { background: $border_active; }
QScrollBar::handle:horizontal:pressed { background: $accent; }
QScrollBar::handle:horizontal:disabled { background: $text_disabled; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }

QListWidget, QTableWidget {
    background: $surface;
    alternate-background-color: $card;
    border: ${border_width}px solid $border;
    border-radius: ${radius_card}px;
    color: $text;
    gridline-color: $border;
    font-size: ${font_size_body}px;
}
QListWidget::item, QTableWidget::item { padding: ${space_8}px ${field_gap}px; min-height: ${table_row_height}px; }
QListWidget::item:hover, QTableWidget::item:hover { background: $hover; }
QListWidget::item:pressed, QTableWidget::item:pressed { background: $surface; }
QListWidget::item:selected, QTableWidget::item:selected { background: $accent; color: $on_accent; }
QListWidget:focus, QTableWidget:focus { border: ${focus_width}px solid $border_active; }
QListWidget:disabled, QTableWidget:disabled { color: $text_disabled; }
QHeaderView::section {
    background: $card;
    color: $text_secondary;
    border: none;
    border-bottom: ${border_width}px solid $border;
    padding: 0 ${field_gap}px;
    min-height: ${table_row_height}px;
    font-size: ${font_size_caption}px;
    font-weight: $font_weight_medium;
}
QTabWidget::pane { border: ${border_width}px solid $border; border-radius: ${radius_card}px; background: $surface; }
QTabBar::tab {
    background: $surface;
    color: $text_secondary;
    padding: 0 ${control_padding_x}px;
    height: ${control_height}px;
    border: ${border_width}px solid $border;
    border-radius: ${radius_control}px;
    margin-right: ${space_4}px;
}
QTabBar::tab:selected { background: $accent; color: $on_accent; border-color: $accent; }
QTabBar::tab:hover:!selected { background: $hover; color: $text; }
QTabBar::tab:focus { border: ${focus_width}px solid $border_active; }
QTabBar::tab:disabled { color: $text_disabled; }

QProgressBar {
    background: $surface;
    border: none;
    border-radius: ${radius_progress}px;
    min-height: ${space_8}px;
    max-height: ${space_8}px;
    text-align: center;
    color: transparent;
}
QProgressBar::chunk { background: $accent; border-radius: ${radius_progress}px; }
QToolTip {
    background: $card;
    color: $text;
    border: ${border_width}px solid $border;
    border-radius: ${radius_control}px;
    padding: ${space_8}px ${field_gap}px;
    font-size: ${font_size_caption}px;
}
QMenu {
    background: $card;
    color: $text;
    border: ${border_width}px solid $border;
    border-radius: ${radius_control}px;
    padding: ${space_4}px;
}
QMenu::item { padding: ${space_8}px ${control_padding_x}px; border-radius: ${radius_indicator}px; }
QMenu::item:hover { background: $hover; }
QMenu::item:selected { background: $accent; color: $on_accent; }
QMenu::item:disabled { color: $text_disabled; }
QMessageBox { background: $surface; color: $text; }

#pill_success, #pill_warning, #pill_error, #pill_info, #pill_playlist {
    background: $surface;
    border: ${border_width}px solid $border;
    border-radius: ${radius_card}px;
    padding: ${space_4}px ${space_8}px;
    font-size: ${font_size_caption}px;
    font-weight: $font_weight_medium;
}
#pill_success { color: $success; border-color: $success; }
#pill_warning { color: $warning; border-color: $warning; }
#pill_error { background: $error_subtle; color: $error; border-color: $error; }
#pill_info { color: $info; border-color: $border_active; }
#pill_playlist { color: $text_secondary; border-color: $border_active; }
#url_bar {
    background: $surface;
    border: ${border_width}px solid $border;
    border-radius: ${radius_control}px;
    color: $text;
    font-size: ${font_size_body}px;
    height: ${control_height}px;
    padding: 0 ${control_padding_x}px;
}
#url_bar:focus { border: ${focus_width}px solid $border_active; background: $card; }
#shortcut_key {
    background: $surface;
    color: $text;
    border: ${border_width}px solid $border;
    border-radius: ${radius_control}px;
    padding: ${space_4}px ${space_8}px;
    font-family: $font_family_qss;
    font-size: ${font_size_caption}px;
    font-weight: $font_weight_medium;
}
#banner {
    background: $surface;
    color: $text;
    padding: ${space_8}px ${control_padding_x}px;
    border-bottom: ${border_width}px solid $border;
    font-weight: $font_weight_semibold;
}
#banner[status="success"] { color: $success; border-bottom-color: $success; }
#banner[status="warning"] { color: $warning; border-bottom-color: $warning; }
#banner[status="error"] { color: $error; border-bottom-color: $error; }
#banner[status="info"] { color: $info; border-bottom-color: $border_active; }
#notification_success, #toast_success, #toast[status="success"], #notification[status="success"] { border-color: $success; }
#notification_warning, #toast_warning, #toast[status="warning"], #notification[status="warning"] { border-color: $warning; }
#notification_error, #toast_error, #toast[status="error"], #notification[status="error"] { border-color: $error; }
#toast[status="info"], #notification[status="info"] { border-color: $border_active; }
#toast { color: $text; }
#notification:hover, #toast:hover { border-color: $border_active; }
#notification:pressed, #toast:pressed { background: $surface; }
#notification:focus, #toast:focus { border: ${focus_width}px solid $border_active; }
#notification:disabled, #toast:disabled { color: $text_disabled; border-color: $border; }
#start_scroll, #float_content_scroll { background: transparent; border: none; }
""")


# Derived values used only by QSS; keeping them here makes the arithmetic
# explicit and testable instead of scattering magic numbers through screens.
_QSS_VALUES: Dict[str, object] = {
    **GLASS_THEME,
}


def build_theme_stylesheet(values: Dict[str, object]) -> str:
    """Generate QSS from a complete or partially overridden token mapping."""
    merged = dict(_QSS_VALUES)
    merged.update(values)
    return _QSS_TEMPLATE.substitute(merged)


def build_glass_stylesheet(font_family: Optional[str] = None) -> str:
    """Return QSS generated from :data:`GLASS_THEME`.

    ``font_family`` is the family actually loaded by QFontDatabase, including
    the Segoe UI fallback when the bundled font cannot be loaded.
    """
    values = dict(GLASS_THEME)
    if font_family:
        values["font_family_qss"] = f"'{font_family}'"
    return build_theme_stylesheet(values)


def _rgb(color: str):
    value = color.lstrip("#")
    if len(value) != 6:
        return (0, 0, 0)
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def _hex_color(channels) -> str:
    return "#" + "".join(
        f"{max(0, min(255, round(channel))):02x}" for channel in channels
    )


def _mix_colors(color: str, other: str, amount: float) -> str:
    return _hex_color(
        a * (1.0 - amount) + b * amount
        for a, b in zip(_rgb(color), _rgb(other))
    )


def _luminance(color: str) -> float:
    channels = [channel / 255 for channel in _rgb(color)]
    linear = [
        value / 12.92 if value <= 0.04045
        else ((value + 0.055) / 1.055) ** 2.4
        for value in channels
    ]
    return sum(
        value * weight
        for value, weight in zip(linear, (0.2126, 0.7152, 0.0722))
    )


def _contrast_ratio(first: str, second: str) -> float:
    first_lum = _luminance(first)
    second_lum = _luminance(second)
    return (
        (max(first_lum, second_lum) + 0.05)
        / (min(first_lum, second_lum) + 0.05)
    )


def _ensure_contrast(
    color: str, background: str, reference: str, minimum: float = 4.5,
) -> str:
    """Lighten or darken a foreground just enough to meet text contrast."""
    if _contrast_ratio(color, background) >= minimum:
        return color
    for step in range(1, 21):
        candidate = _mix_colors(color, reference, step / 20)
        if _contrast_ratio(candidate, background) >= minimum:
            return candidate
    return reference


def _contrast_foreground(background: str) -> str:
    """Choose a readable neutral foreground for legacy accent colors."""
    def luminance(value: str) -> float:
        value = value.lstrip("#")
        if len(value) != 6:
            return 0.0
        channels = [int(value[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in channels]
        return sum(v * w for v, w in zip(linear, (0.2126, 0.7152, 0.0722)))
    background_lum = luminance(background)
    white_lum = luminance("#FFFFFF")
    dark_lum = luminance(COLORS["background"])
    white_ratio = (max(white_lum, background_lum) + 0.05) / (min(white_lum, background_lum) + 0.05)
    dark_ratio = (max(dark_lum, background_lum) + 0.05) / (min(dark_lum, background_lum) + 0.05)
    return "#FFFFFF" if white_ratio >= dark_ratio else COLORS["background"]


def legacy_theme_values(palette: Dict[str, str]) -> Dict[str, object]:
    """Resolve both legacy names and canonical semantic names for a palette.

    Existing settings and pages use names such as ``text0`` and ``bg1``;
    the component layer uses semantic names such as ``text`` and ``surface``.
    Resolving both here prevents a theme switch from silently falling back to
    Glass colors.
    """
    accent = palette.get("accent", COLORS["accent"])
    accent_hover = palette.get("accent_hover", palette.get("accent2", COLORS["accent_hover"]))
    accent_pressed = palette.get("accent_pressed", accent)
    values: Dict[str, object] = dict(palette)
    values.update({
        "background": palette.get("bg0", COLORS["background"]),
        "surface": palette.get("bg1", COLORS["surface"]),
        "card": palette.get("bg2", COLORS["card"]),
        "hover": palette.get("bg3", COLORS["hover"]),
        "border": palette.get("border", palette.get("bg4", COLORS["border"])),
        "border_active": accent,
        "text": palette.get("text0", COLORS["text"]),
        "text_secondary": palette.get("text2", COLORS["text_secondary"]),
        "text_disabled": palette.get("text3", COLORS["text_disabled"]),
        "accent": accent,
        "accent_hover": accent_hover,
        "accent_pressed": accent_pressed,
        "success": palette.get("success", COLORS["success"]),
        "warning": palette.get("warning", COLORS["warning"]),
        "error": palette.get("error", COLORS["error"]),
        "error_subtle": palette.get("error_subtle", COLORS["error_subtle"]),
        "info": palette.get("info", COLORS["text_secondary"]),
        "on_accent": _contrast_foreground(accent),
        "on_accent_hover": _contrast_foreground(accent_hover),
        "on_accent_pressed": _contrast_foreground(accent_pressed),
        "on_status": COLORS["background"],
    })
    values.update({
        "bg0": values["background"], "bg1": values["surface"],
        "bg2": values["card"], "bg3": values["hover"],
        "bg4": palette.get("bg4", values["border"]), "bg5": values["hover"],
        "text0": values["text"], "text1": palette.get("text1", values["text"]),
        "text2": values["text_secondary"], "text3": values["text_disabled"],
        "accent2": accent_hover, "accent_strong": accent,
        "video": palette.get("video", accent),
        "audio": palette.get("audio", accent_hover),
        "playlist": palette.get("playlist", accent),
    })

    # A single dark-red surface does not work on both dark and light cards.
    # Derive it from a neutral base, then keep every textual status readable.
    card_is_light = _luminance(values["card"]) > 0.5
    neutral_base = "#FFFFFF" if card_is_light else COLORS["background"]
    values["error_subtle"] = _mix_colors(
        neutral_base, values["error"], 0.12,
    )
    for key in (
        "text_secondary", "success", "warning", "error", "info",
        "video", "audio", "playlist",
    ):
        values[key] = _ensure_contrast(
            values[key], values["card"], values["text"],
        )
        values[key] = _ensure_contrast(
            values[key], values["surface"], values["text"],
        )
    values["error"] = _ensure_contrast(
        values["error"], values["error_subtle"], values["text"],
    )
    values["on_status"] = _contrast_foreground(values["error"])
    # Keep compatibility aliases synchronized with the normalized values.
    values["text2"] = values["text_secondary"]
    values["accent2"] = values["accent_hover"]
    values["accent_strong"] = values["accent"]
    return values


def build_legacy_stylesheet(
    palette: Dict[str, str], font_family: Optional[str] = None,
) -> str:
    """Adapt a legacy palette to the canonical metrics and QSS template."""
    values = legacy_theme_values(palette)
    if font_family:
        values["font_family_qss"] = f"'{font_family}'"
    return build_theme_stylesheet(values)


def write_stylesheet(path: Optional[Path] = None) -> Path:
    """Write and return the generated QSS file (``src/style.qss`` by default)."""
    target = Path(path) if path is not None else STYLESHEET_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(build_glass_stylesheet(), encoding="utf-8")
    return target


def load_stylesheet(font_family: Optional[str] = None) -> str:
    """Load the generated glass stylesheet for application startup.

    The checked-in QSS is the runtime artifact; generation remains available
    as a fallback if an installation does not include that file.  Passing the
    family returned by :func:`load_inter_font` also preserves the Segoe UI
    fallback when the bundled font cannot be loaded.
    """
    family = font_family
    try:
        qss = STYLESHEET_PATH.read_text(encoding="utf-8")
    except OSError:
        return build_glass_stylesheet(family or load_inter_font())
    if family and family != "Inter Variable":
        escaped = family.replace("\\", "\\\\").replace("'", "\\'")
        qss = qss.replace("'Inter Variable'", f"'{escaped}'")
    return qss


_FONT_LOADED = False
_FONT_FAMILY = "Segoe UI"


def load_inter_font() -> str:
    """Load the bundled Inter TTF with QFontDatabase and return its family.

    Segoe UI remains the fallback when Qt is unavailable, the font is missing,
    or the platform cannot load the font.  Successful loads are idempotent;
    a failed early attempt can be retried after Qt is initialized.
    """
    global _FONT_LOADED, _FONT_FAMILY
    if _FONT_LOADED:
        return _FONT_FAMILY
    try:
        from PySide6.QtGui import QFontDatabase

        loaded_ids = []
        for filename in EFFECTS["font_files"]:
            path = Path(filename)
            if not path.is_file():
                continue
            font_id = QFontDatabase.addApplicationFont(str(path))
            if isinstance(font_id, int) and font_id >= 0:
                loaded_ids.append(font_id)
        if loaded_ids:
            families = QFontDatabase.applicationFontFamilies(loaded_ids[0])
            if isinstance(families, (list, tuple)) and families:
                _FONT_FAMILY = str(families[0])
            else:
                _FONT_FAMILY = "Segoe UI"
            _FONT_LOADED = True
        else:
            _FONT_FAMILY = "Segoe UI"
    except (ImportError, OSError, RuntimeError, TypeError, ValueError):
        _FONT_FAMILY = "Segoe UI"
    return _FONT_FAMILY


def D(key: str):
    """Return a dimension/token from the canonical design system."""
    if key not in GLASS_THEME:
        raise KeyError(f"Unknown design token: {key}")
    return GLASS_THEME[key]


def tokens(keys: Iterable[str]) -> Dict[str, object]:
    """Return several tokens at once for layout construction."""
    return {key: D(key) for key in keys}


def color_rule(color: str) -> str:
    """Build the sole fallback color rule for dynamic, unknown colors."""
    return f"color: {color};"


if __name__ == "__main__":
    output = write_stylesheet()
    print(f"Generated {output}")


__all__ = [
    "ASSET_DIR", "COLORS", "D", "EFFECTS", "FONT_DIR", "GLASS_THEME",
    "ICON_DIR", "LAYOUT", "SPACING", "STYLESHEET_PATH", "TYPOGRAPHY",
    "build_glass_stylesheet", "build_legacy_stylesheet", "legacy_theme_values",
    "load_inter_font", "load_stylesheet", "tokens", "write_stylesheet",
]

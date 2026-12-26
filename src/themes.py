THEMES = {
    "midnight": {
        "name": "Midnight",
        "bg0": "#080b12", "bg1": "#0d1117", "bg2": "#161b22",
        "bg3": "#21262d", "bg4": "#30363d",
        "accent": "#ff4757", "accent2": "#ff6b81",
        "success": "#3fb950", "warning": "#d29922",
        "error": "#f85149", "info": "#58a6ff",
        "text0": "#f0f6fc", "text1": "#c9d1d9",
        "text2": "#8b949e", "text3": "#484f58",
        "border": "#30363d",
        "video": "#ff4757", "audio": "#58a6ff", "playlist": "#bc8cff",
    },
    "obsidian": {
        "name": "Obsidian",
        # Palette aligned with the supplied reference design.
        "bg0": "#0a0a0a", "bg1": "#0d0d0d", "bg2": "#141414",
        "bg3": "#1a1a1a", "bg4": "#2a2a2a",
        "accent": "#e63946", "accent2": "#ff4757",
        "success": "#00cc66", "warning": "#ffaa00",
        "error": "#ff3333", "info": "#4a90d9",
        "text0": "#ffffff", "text1": "#b3b3b3",
        "text2": "#666666", "text3": "#444444",
        "border": "#2a2a2a",
        "video": "#e63946", "audio": "#4a90d9", "playlist": "#a855f7",
    },
    "ocean": {
        "name": "Ocean",
        "bg0": "#0a0f1e", "bg1": "#0f1829", "bg2": "#162035",
        "bg3": "#1e2d47", "bg4": "#263a5a",
        "accent": "#00b4d8", "accent2": "#48cae4",
        "success": "#06d6a0", "warning": "#ffd166",
        "error": "#ef476f", "info": "#4cc9f0",
        "text0": "#e8f4fd", "text1": "#b8d4e8",
        "text2": "#7098ba", "text3": "#3d6080",
        "border": "#1e3a55",
        "video": "#00b4d8", "audio": "#06d6a0", "playlist": "#7b2d8b",
    },
    "dracula": {
        "name": "Dracula",
        "bg0": "#191a21", "bg1": "#1e1f29", "bg2": "#282a36",
        "bg3": "#343746", "bg4": "#44475a",
        "accent": "#ff79c6", "accent2": "#ff92d0",
        "success": "#50fa7b", "warning": "#f1fa8c",
        "error": "#ff5555", "info": "#8be9fd",
        "text0": "#f8f8f2", "text1": "#e2e2dc",
        "text2": "#bd93f9", "text3": "#6272a4",
        "border": "#44475a",
        "video": "#ff79c6", "audio": "#8be9fd", "playlist": "#bd93f9",
    },
    "ash": {
        "name": "Ash (Light)",
        "bg0": "#f8f9fa", "bg1": "#f1f3f4", "bg2": "#e8eaed",
        "bg3": "#dadce0", "bg4": "#bdc1c6",
        "accent": "#d93025", "accent2": "#ea4335",
        "success": "#188038", "warning": "#e37400",
        "error": "#c5221f", "info": "#1a73e8",
        "text0": "#202124", "text1": "#3c4043",
        "text2": "#5f6368", "text3": "#9aa0a6",
        "border": "#dadce0",
        "video": "#d93025", "audio": "#1a73e8", "playlist": "#7627bb",
    },
}

CURRENT_THEME = "midnight"

def T(key: str) -> str:
    # Fall back to Midnight if an old/corrupt settings file contains an
    # unknown theme instead of preventing the application from starting.
    return THEMES.get(CURRENT_THEME, THEMES["midnight"]).get(key, "#ff0000")

def build_stylesheet(theme_key: str) -> str:
    t = THEMES.get(theme_key, THEMES["midnight"])
    return f"""
* {{ outline: none; }}
QWidget {{
    background-color: {t['bg1']};
    color: {t['text1']};
    font-family: 'Segoe UI', 'SF Pro Display', system-ui;
    font-size: 13px;
    selection-background-color: {t['accent']};
    selection-color: #ffffff;
}}
QMainWindow {{ background-color: {t['bg0']}; }}
QScrollBar:vertical {{
    background: {t['bg2']}; width: 6px; border-radius: 3px;
}}
QScrollBar::handle:vertical {{
    background: {t['bg4']}; border-radius: 3px; min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{ background: {t['accent']}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{
    background: {t['bg2']}; height: 6px; border-radius: 3px;
}}
QScrollBar::handle:horizontal {{
    background: {t['bg4']}; border-radius: 3px;
}}
QLineEdit {{
    background-color: {t['bg3']}; border: 1.5px solid {t['border']};
    border-radius: 8px; padding: 8px 14px; color: {t['text0']}; font-size: 13px;
}}
QLineEdit:focus {{ border-color: {t['accent']}; background-color: {t['bg2']}; }}
QLineEdit::placeholder {{ color: {t['text3']}; }}
QComboBox {{
    background-color: {t['bg3']}; border: 1.5px solid {t['border']};
    border-radius: 7px; padding: 6px 12px; color: {t['text1']}; min-width: 80px;
}}
QComboBox:hover {{ border-color: {t['accent']}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow {{ image: none; width: 0; }}
QComboBox QAbstractItemView {{
    background-color: {t['bg3']}; border: 1px solid {t['border']};
    border-radius: 6px; color: {t['text1']};
    selection-background-color: {t['accent']}; selection-color: #fff; padding: 4px;
}}
QCheckBox {{ color: {t['text1']}; spacing: 10px; }}
QCheckBox::indicator {{
    width: 18px; height: 18px; border: 1.5px solid {t['border']};
    border-radius: 4px; background: {t['bg3']};
}}
QCheckBox::indicator:checked {{
    background: {t['accent']}; border-color: {t['accent']};
}}
QProgressBar {{
    background-color: {t['bg3']}; border-radius: 4px;
    height: 6px; text-align: center; color: transparent;
}}
QProgressBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {t['accent']}, stop:1 {t['accent2']});
    border-radius: 4px;
}}
QToolTip {{
    background-color: {t['bg3']}; border: 1px solid {t['border']};
    color: {t['text0']}; padding: 6px 10px; border-radius: 6px; font-size: 12px;
}}
QTabWidget::pane {{
    border: 1px solid {t['border']}; border-radius: 8px; background: {t['bg2']};
}}
QTabBar::tab {{
    background: {t['bg3']}; color: {t['text2']}; padding: 8px 18px;
    border-top-left-radius: 7px; border-top-right-radius: 7px;
    margin-right: 2px; font-weight: 600;
}}
QTabBar::tab:selected {{ background: {t['accent']}; color: #ffffff; }}
QTabBar::tab:hover:!selected {{ background: {t['bg4']}; color: {t['text0']}; }}
QTableWidget {{
    background-color: {t['bg2']}; border: 1px solid {t['border']};
    border-radius: 8px; gridline-color: {t['bg3']};
}}
QHeaderView::section {{
    background-color: {t['bg3']}; color: {t['text2']}; padding: 8px;
    border: none; font-weight: 700; font-size: 11px;
    letter-spacing: 0.8px; text-transform: uppercase;
}}
QTableWidget::item {{ padding: 8px; border-bottom: 1px solid {t['bg3']}; }}
QTableWidget::item:selected {{ background: {t['bg4']}; color: {t['text0']}; }}
QListWidget {{
    background-color: {t['bg3']}; border: 1px solid {t['border']};
    border-radius: 8px; color: {t['text1']}; padding: 4px;
}}
QListWidget::item {{ padding: 4px 6px; border-radius: 4px; }}
QListWidget::item:selected {{ background: {t['accent']}22; color: {t['text0']}; }}
QMenu {{
    background: {t['bg3']}; border: 1px solid {t['border']};
    border-radius: 8px; padding: 4px;
}}
QMenu::item {{ padding: 7px 16px; border-radius: 5px; color: {t['text1']}; }}
QMenu::item:selected {{ background: {t['accent']}; color: #fff; }}
QMessageBox {{ background: {t['bg2']}; }}
#sidebar {{ background-color: {t['bg1']}; border-right: 1px solid {t['border']}; }}
#logo_title {{
    font-size: 20px; font-weight: 900; color: {t['text0']}; letter-spacing: -1px;
}}
#logo_sub {{
    font-size: 11px; font-weight: 700; color: {t['accent']};
    letter-spacing: 2px; text-transform: uppercase;
}}
#nav_btn {{
    background: transparent; border: none; border-radius: 8px;
    color: {t['text2']}; text-align: left; padding: 10px 16px;
    font-size: 13px; font-weight: 500;
}}
#nav_btn:hover {{ background: {t['bg3']}; color: {t['text0']}; }}
#nav_btn_active {{
    background: {t['bg3']}; border: none;
    border-left: 3px solid {t['accent']}; border-radius: 8px;
    color: {t['text0']}; text-align: left;
    padding: 10px 13px 10px 13px; font-size: 13px; font-weight: 700;
}}
#card {{
    background-color: {t['bg2']}; border: 1px solid {t['border']}; border-radius: 12px;
}}
#card_hover:hover {{ background-color: {t['bg3']}; border-color: {t['accent']}; }}
#btn_primary {{
    background: {t['accent']}; color: #ffffff; border: none;
    border-radius: 8px; padding: 9px 20px; font-weight: 700; font-size: 13px;
}}
#btn_primary:hover {{ background: {t['accent2']}; }}
#btn_primary:pressed {{ background: {t['accent']}; }}
#btn_primary:disabled {{ background: {t['bg4']}; color: {t['text3']}; }}
#btn_secondary {{
    background: {t['bg3']}; color: {t['text1']};
    border: 1px solid {t['border']}; border-radius: 8px;
    padding: 8px 18px; font-weight: 600;
}}
#btn_secondary:hover {{
    background: {t['bg4']}; border-color: {t['accent']}; color: {t['text0']};
}}
#btn_secondary:pressed {{ background: {t['bg3']}; }}
#btn_danger {{
    background: transparent; color: {t['error']};
    border: 1px solid {t['error']}; border-radius: 8px;
    padding: 8px 18px; font-weight: 600;
}}
#btn_danger:hover {{ background: {t['error']}; color: #fff; }}
#btn_icon {{
    background: transparent; border: none; color: {t['text2']};
    border-radius: 6px; padding: 5px; font-size: 14px;
}}
#btn_icon:hover {{ background: {t['bg3']}; color: {t['text0']}; }}
#page_title {{
    font-size: 24px; font-weight: 800; color: {t['text0']}; letter-spacing: -0.5px;
}}
#section_label {{
    font-size: 11px; font-weight: 700; color: {t['text3']};
    letter-spacing: 1.2px; text-transform: uppercase;
}}
#url_bar {{
    background-color: {t['bg2']}; border: 2px solid {t['border']};
    border-radius: 10px; padding: 10px 16px; color: {t['text0']}; font-size: 14px;
}}
#url_bar:focus {{ border-color: {t['accent']}; background-color: {t['bg1']}; }}
#pill_success {{
    background: {t['success']}22; color: {t['success']};
    border: 1px solid {t['success']}44; border-radius: 12px;
    padding: 3px 10px; font-size: 11px; font-weight: 700;
}}
#pill_warning {{
    background: {t['warning']}22; color: {t['warning']};
    border: 1px solid {t['warning']}44; border-radius: 12px;
    padding: 3px 10px; font-size: 11px; font-weight: 700;
}}
#pill_error {{
    background: {t['error']}22; color: {t['error']};
    border: 1px solid {t['error']}44; border-radius: 12px;
    padding: 3px 10px; font-size: 11px; font-weight: 700;
}}
#pill_info {{
    background: {t['info']}22; color: {t['info']};
    border: 1px solid {t['info']}44; border-radius: 12px;
    padding: 3px 10px; font-size: 11px; font-weight: 700;
}}
#pill_playlist {{
    background: {t['playlist']}22; color: {t['playlist']};
    border: 1px solid {t['playlist']}44; border-radius: 12px;
    padding: 3px 10px; font-size: 11px; font-weight: 700;
}}
#download_card {{
    background: {t['bg2']}; border: 1px solid {t['border']};
    border-radius: 10px; padding: 12px;
}}
#float_win {{
    background-color: {t['bg1']}; border: 1.5px solid {t['border']}; border-radius: 14px;
}}
#quick_header {{
    background-color: {t['bg1']}; border-bottom: 1px solid {t['border']};
}}
#shortcut_overlay {{
    background-color: {t['bg2']}; border: 1.5px solid {t['border']}; border-radius: 14px;
}}
#shortcut_key {{
    background: {t['bg4']}; color: {t['text0']};
    border: 1px solid {t['border']}; border-radius: 5px;
    padding: 2px 8px; font-family: monospace; font-size: 12px; font-weight: 700;
}}
"""

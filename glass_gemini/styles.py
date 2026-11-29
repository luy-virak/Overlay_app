"""Qt stylesheet for widgets and CSS for the chat transcript."""

from glass_gemini.config import IS_MAC

_UI_FONT = "'.AppleSystemUIFont', 'Helvetica Neue', sans-serif" if IS_MAC else "'Segoe UI', sans-serif"
_MONO_FONT = "'Menlo', 'SF Mono', monospace" if IS_MAC else "Consolas, monospace"

STYLE = f"""
QWidget {{ color: #FFFFFF; font-family: {_UI_FONT}; font-size: 10pt; }}
QLabel#title {{ font-weight: 600; color: #FFFFFF; padding-left: 4px; }}
QTextBrowser, QPlainTextEdit {{
    background: transparent;
    border: none;
    border-radius: 8px;
    padding: 6px;
    selection-background-color: rgba(138,180,255,120);
}}
QPlainTextEdit {{ border-top: 1px solid rgba(255,255,255,40); border-radius: 0; }}
QPushButton#tb {{
    background: transparent; border: none; border-radius: 6px;
    padding: 2px 8px; font-size: 11pt; color: #FFFFFF;
}}
QPushButton#tb:hover   {{ background: rgba(255,255,255,30); }}
QPushButton#tb:checked {{ background: rgba(138,180,255,80); }}
QPushButton#close:hover {{ background: #C42B1C; }}
QPushButton#send {{
    background: rgba(138,180,255,90); border: none; border-radius: 8px;
    font-size: 13pt; min-width: 40px;
}}
QPushButton#send:hover    {{ background: rgba(138,180,255,150); }}
QPushButton#send:disabled {{ background: rgba(255,255,255,20); color: #888; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: rgba(255,255,255,60); border-radius: 3px; min-height: 24px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}
"""

CHAT_CSS = f"""
body {{ color: #FFFFFF; font-family: {_UI_FONT}; font-size: 10.5pt; }}
.you  {{ color: #FFFFFF; font-weight: 600; margin-top: 10px; margin-bottom: 2px; }}
.ai   {{ color: #FFFFFF; font-weight: 600; margin-top: 10px; margin-bottom: 2px; }}
.err  {{ color: #FF8A8A; }}
.hint {{ color: #FFFFFF; font-size: 9pt; }}
pre  {{ background-color: #1C1C26; font-family: {_MONO_FONT}; font-size: 9.5pt; }}
code {{ background-color: #2A2A38; font-family: {_MONO_FONT}; }}
a {{ color: #8AB4FF; }}
"""

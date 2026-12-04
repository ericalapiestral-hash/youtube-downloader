"""Connector / MONO design system. Neutral surfaces, restrained semantic accents."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QPen

DARK=dict(bg='#101113',panel='#191A1D',field='#121316',text='#F4F4F5',muted='#A5A7AD',border='#303237',button='#24262A',hover='#303238',pressed='#202126',head='#202226',accent='#F0F0F1',onaccent='#151619',primaryhover='#D7D8DB',sel='#33363C',disabled='#202125',dim='#777981',focus='#B8BBC3',success='#86C8A4',danger='#E6A0A0',track='#303237')
LIGHT=dict(bg='#F3F3F4',panel='#FFFFFF',field='#F8F8F9',text='#1B1C20',muted='#62656C',border='#DADBE0',button='#EFEFF1',hover='#E4E5E8',pressed='#DADCE0',head='#F4F4F5',accent='#202125',onaccent='#FFFFFF',primaryhover='#3C3D42',sel='#E0E2E7',disabled='#ECEDEF',dim='#8B8E95',focus='#5E626D',success='#24764B',danger='#A83636',track='#E1E2E6')
PLATFORM_COLORS={'YouTube':'#E44848','치지직':'#00B779','SOOP':'#687DF0','Twitch':'#9362D5','Kick':'#66B742','TikTok':'#5A9D9D','Instagram':'#C35D8D','X':'#8C9098','Vimeo':'#409AC7','네이버 TV':'#00A66A'}
def platform_icon(name):
    pix=QPixmap(20,20);pix.fill(Qt.GlobalColor.transparent)
    p=QPainter(pix);p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor(PLATFORM_COLORS.get(name,'#899098')));p.drawRoundedRect(2,2,16,16,5,5)
    p.setPen(QColor('#FFFFFF'));p.drawText(pix.rect(),Qt.AlignmentFlag.AlignCenter,'▶');p.end()
    return QIcon(pix)

def stylesheet(dark):
    c=DARK if dark else LIGHT
    return f"""
    QWidget {{ background:{c['bg']}; color:{c['text']}; font-family:'Segoe UI','Malgun Gothic'; font-size:13px; }}
    QScrollArea {{ border:0; background:{c['bg']}; }}
    QScrollArea > QWidget > QWidget {{ background:{c['bg']}; }}
    QFrame#banner {{ background:{c['panel']}; border:1px solid {c['border']}; border-radius:14px; }}
    QFrame#banner QLabel {{ background:transparent; border:0; }}
    QLabel#brand {{ font-size:30px; font-weight:600; letter-spacing:1px; }}
    QLabel#subtitle,QLabel#version {{ font-size:11px; color:{c['muted']}; }}
    QLabel#muted {{ color:{c['muted']}; }}
    QLabel#phase {{ font-size:14px; font-weight:600; }}
    QGroupBox {{ background:{c['panel']}; border:1px solid {c['border']}; border-radius:12px; margin-top:14px; font-weight:600; }}
    QGroupBox::title {{ subcontrol-origin:margin; left:14px; padding:0 6px; background:{c['bg']}; color:{c['text']}; }}
    QGroupBox QLabel,QGroupBox QCheckBox,QFrame#status QLabel,QFrame#status QCheckBox {{ background:transparent; font-weight:400; }}
    QLineEdit,QComboBox,QSpinBox,QPlainTextEdit,QTableWidget {{ background:{c['field']}; border:1px solid {c['border']}; border-radius:8px; selection-background-color:{c['sel']}; selection-color:{c['text']}; }}
    QLineEdit,QComboBox,QSpinBox {{ padding:5px 9px; }}
    QLineEdit:focus,QComboBox:focus,QSpinBox:focus,QPlainTextEdit:focus {{ border:1px solid {c['focus']}; }}
    QLineEdit:disabled,QComboBox:disabled,QSpinBox:disabled {{ color:{c['dim']}; background:{c['disabled']}; }}
    QComboBox::drop-down {{ width:24px; border-left:1px solid {c['border']}; }}
    QComboBox QAbstractItemView {{ background:{c['panel']}; border:1px solid {c['border']}; selection-background-color:{c['sel']}; }}
    QPushButton {{ background:{c['button']}; border:1px solid {c['border']}; border-radius:8px; padding:6px 12px; font-weight:500; }}
    QPushButton:hover {{ background:{c['hover']}; }}
    QPushButton:pressed {{ background:{c['pressed']}; }}
    QPushButton:focus {{ border:1px solid {c['focus']}; }}
    QPushButton:disabled,QPushButton#primary:disabled,QPushButton#secondary:disabled {{ color:{c['dim']}; background:{c['disabled']}; border:1px solid {c['border']}; }}
    QPushButton#hamburger {{ background:transparent; border:1px solid transparent; border-radius:8px; padding:0; }}
    QPushButton#hamburger:hover {{ background:{c['hover']}; border-color:{c['border']}; }}
    QPushButton#hamburger:focus {{ border-color:{c['focus']}; }}
    QPushButton#hamburger::menu-indicator {{ image:none; width:0; }}
    QMenu#workspaceMenu {{ padding:6px; border-radius:8px; }}
    QMenu#workspaceMenu::item {{ padding:10px 22px 10px 28px; border-radius:5px; }}
    QMenu#workspaceMenu::separator {{ height:1px; background:{c['border']}; margin:5px 7px; }}
    QPushButton#secondary {{ background:{c['button']}; border:1px solid {c['focus']}; font-weight:600; }}
    QPushButton#secondary:hover {{ background:{c['hover']}; }}
    QPushButton#primary {{ color:{c['onaccent']}; background:{c['accent']}; border:1px solid {c['accent']}; font-weight:700; }}
    QPushButton#primary:hover {{ background:{c['primaryhover']}; }}
    QPushButton#primary:pressed {{ background:{c['primaryhover']}; }}
    QLabel#thumbnail {{ background:{c['field']}; border:1px solid {c['border']}; border-radius:9px; color:{c['muted']}; }}
    QHeaderView::section {{ background:{c['head']}; border:0; border-bottom:1px solid {c['border']}; padding:7px; color:{c['muted']}; font-weight:600; }}
    QTableWidget {{ gridline-color:{c['border']}; alternate-background-color:{c['panel']}; outline:0; }}
    QTableWidget::item {{ padding:4px 7px; border-bottom:1px solid {c['border']}; }}
    QTableWidget::item:selected {{ background:{c['sel']}; color:{c['text']}; }}
    QProgressBar {{ border:1px solid {c['border']}; border-radius:8px; background:{c['track']}; text-align:center; color:{c['text']}; font-weight:600; }}
    QProgressBar::chunk {{ background:{c['accent']}; border-radius:7px; }}
    QFrame#commandBar {{ background:{c['panel']}; border-top:1px solid {c['border']}; }}
    QFrame#status {{ border-top:1px solid {c['border']}; background:{c['panel']}; }}
    QMenuBar,QMenu,QTabWidget::pane {{ background:{c['panel']}; }}
    QMenu {{ border:1px solid {c['border']}; padding:4px; }}
    QMenu::item:selected,QMenuBar::item:selected {{ background:{c['sel']}; }}
    QTabWidget::pane {{ border:1px solid {c['border']}; border-radius:8px; }}
    QTabBar::tab {{ background:{c['bg']}; color:{c['muted']}; border:0; padding:10px 15px; }}
    QTabBar::tab:selected {{ background:{c['panel']}; color:{c['text']}; border-bottom:2px solid {c['accent']}; font-weight:600; }}
    QScrollBar:vertical {{ background:{c['bg']}; width:10px; margin:0; }}
    QScrollBar::handle:vertical {{ background:{c['border']}; border-radius:4px; min-height:28px; }}
    QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{ height:0; }}
    QToolTip {{ background:{c['panel']}; color:{c['text']}; border:1px solid {c['border']}; }}
    """

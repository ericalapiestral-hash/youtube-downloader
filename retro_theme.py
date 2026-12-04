"""Retro Modern 3.1: stable widget geometry and semantic colors."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor

DARK=dict(bg='#252B32',panel='#323A43',field='#1E252C',text='#E8EDF3',muted='#AAB6C3',light='#566370',shadow='#141A20',button='#3C4650',hover='#4B5865',pressed='#29333D',head='#424E5B',accent='#0F8B8D',sel='#294C59',disabled='#303840',dim='#87929E')
LIGHT=dict(bg='#DDDFE1',panel='#ECEEED',field='#FCFDFC',text='#233340',muted='#52616D',light='#FFFFFF',shadow='#949EA5',button='#E3E6E7',hover='#F0F2F3',pressed='#C9CED3',head='#CED5D8',accent='#087F83',sel='#CBE5E7',disabled='#D7DBDE',dim='#68747D')
PLATFORM_COLORS={'YouTube':'#FF4444','치지직':'#00C98B','SOOP':'#617DF5','Twitch':'#9146FF','Kick':'#53FC18','TikTok':'#27B8BD','Instagram':'#DA599B','X':'#89949F','Vimeo':'#409AC7','네이버 TV':'#00A66A'}
def platform_icon(name):
    pix=QPixmap(16,16);pix.fill(Qt.GlobalColor.transparent)
    p=QPainter(pix);p.fillRect(1,1,14,14,QColor(PLATFORM_COLORS.get(name,'#89949F')))
    p.setPen(QColor('#172636') if name in ('치지직','Kick','TikTok','네이버 TV') else QColor('#FFFFFF'))
    p.drawText(pix.rect(),Qt.AlignmentFlag.AlignCenter,'▶');p.end()
    return QIcon(pix)

def stylesheet(dark):
    c=DARK if dark else LIGHT
    return f"""
    QWidget {{ background:{c['bg']}; color:{c['text']}; font-family:'Segoe UI','Malgun Gothic'; font-size:13px; }}
    QScrollArea {{ border:0; background:{c['bg']}; }}
    QFrame#banner {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #173B63,stop:1 #1D687D); border:1px solid #173149; border-top-color:#7899AD; }}
    QFrame#banner QLabel {{ background:transparent; color:#FFFFFF; }}
    QLabel#brand {{ font-size:24px; font-weight:600; }}
    QLabel#subtitle,QLabel#version {{ font-size:11px; color:#BCD5E2; }}
    QLabel#muted {{ color:{c['muted']}; }}
    QGroupBox {{ background:{c['panel']}; border:1px solid {c['shadow']}; border-top-color:{c['light']}; border-left-color:{c['light']}; margin-top:12px; font-weight:600; }}
    QGroupBox::title {{ subcontrol-origin:margin; left:12px; padding:0 5px; background:{c['bg']}; }}
    QGroupBox QLabel,QGroupBox QCheckBox,QFrame#status QLabel,QFrame#status QCheckBox {{ background:transparent; font-weight:400; }}
    QLineEdit,QComboBox,QSpinBox,QPlainTextEdit,QTableWidget {{ background:{c['field']}; border:1px solid {c['shadow']}; border-bottom-color:{c['light']}; border-right-color:{c['light']}; selection-background-color:{c['sel']}; selection-color:{c['text']}; }}
    QLineEdit,QComboBox,QSpinBox {{ padding:3px 7px; }}
    QLineEdit:focus,QComboBox:focus,QSpinBox:focus {{ border:1px solid {c['accent']}; }}
    QComboBox::drop-down {{ width:24px; border-left:1px solid {c['shadow']}; }}
    QComboBox QAbstractItemView {{ background:{c['field']}; selection-background-color:{c['sel']}; }}
    QPushButton {{ background:{c['button']}; border:1px solid {c['shadow']}; border-top-color:{c['light']}; border-left-color:{c['light']}; padding:4px 10px; }}
    QPushButton:hover {{ background:{c['hover']}; }}
    QPushButton:pressed {{ background:{c['pressed']}; border-top-color:{c['shadow']}; border-left-color:{c['shadow']}; border-bottom-color:{c['light']}; border-right-color:{c['light']}; }}
    QPushButton:focus {{ border:1px solid {c['accent']}; }}
    QPushButton:disabled {{ color:{c['dim']}; background:{c['disabled']}; }}
    QPushButton#secondary {{ background:{c['sel']}; border:1px solid {c['accent']}; font-weight:600; }}
    QPushButton#secondary:disabled {{ background:{c['disabled']}; color:{c['dim']}; }}
    QPushButton#primary {{ color:white; background:{c['accent']}; border:1px solid #034E53; border-top-color:#63B8B6; border-left-color:#63B8B6; font-weight:700; }}
    QPushButton#primary:hover {{ background:#0B777A; }}
    QPushButton#primary:pressed {{ background:#0A6C6E; border-top-color:#034E53; border-left-color:#034E53; }}
    QPushButton#primary:disabled {{ background:{c['disabled']}; color:{c['dim']}; }}
    QLabel#thumbnail {{ background:{c['field']}; border:1px solid {c['shadow']}; color:{c['muted']}; }}
    QHeaderView::section {{ background:{c['head']}; border:1px solid {c['shadow']}; border-top-color:{c['light']}; border-left-color:{c['light']}; padding:4px; }}
    QTableWidget {{ gridline-color:{c['head']}; }}
    QTableWidget::item {{ padding:2px 5px; }}
    QProgressBar {{ border:1px solid {c['shadow']}; border-bottom-color:{c['light']}; background:{c['field']}; text-align:center; }}
    QProgressBar::chunk {{ background:{c['accent']}; width:10px; margin:1px; }}
    QFrame#status {{ border-top:1px solid {c['shadow']}; background:{c['panel']}; }}
    QMenuBar,QMenu,QTabWidget::pane {{ background:{c['panel']}; }}
    QMenu::item:selected,QMenuBar::item:selected {{ background:{c['sel']}; }}
    QTabBar::tab {{ background:{c['button']}; border:1px solid {c['shadow']}; padding:7px 12px; }}
    QTabBar::tab:selected {{ background:{c['sel']}; border-top:2px solid {c['accent']}; }}
    QToolTip {{ background:{c['field']}; color:{c['text']}; border:1px solid {c['shadow']}; }}
    """

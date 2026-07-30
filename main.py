import sys
import re
import xml.etree.ElementTree as ET
import requests
import sqlite3
import os
import time
import json
from statistics import median, mean
from datetime import datetime
from PySide6.QtCore import (
    QObject, Signal, QThread, QDateTime, Qt, QTimer, QPointF, QTime, QProcess,
    QUrl
)
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QGridLayout, QToolTip,
    QHBoxLayout, QVBoxLayout, QComboBox, QPushButton, QLabel,
    QSizePolicy, QSystemTrayIcon, QMenu, QTabWidget, QLineEdit,
    QSpinBox, QDoubleSpinBox, QCheckBox, QFormLayout, QGroupBox,
    QMessageBox
)
from PySide6.QtCharts import (
    QChart, QChartView, QLineSeries, QDateTimeAxis, QValueAxis
)
from PySide6.QtGui import QPainter, QCursor, QPen, QColor, QBrush, QFont, QIcon, QPixmap, QDesktopServices, QPalette
from PySide6.QtGui import QDesktopServices

# ============================================================
#  ПУТИ ПО УМОЛЧАНИЮ (НА ДИСКЕ C)
# ============================================================
BASE_DIR = r"C:\ELF Modem Graph"
DB_FOLDER = os.path.join(BASE_DIR, "BD")
PLOTS_FOLDER = os.path.join(BASE_DIR, "BD_Photo")
CONFIG_FILE = os.path.join(BASE_DIR, "config.json")

# Создаём папки, если их нет
for folder in (BASE_DIR, DB_FOLDER, PLOTS_FOLDER):
    if not os.path.exists(folder):
        os.makedirs(folder)

# ============================================================
#  КОНФИГУРАЦИЯ ПО УМОЛЧАНИЮ (будут переопределены из файла)
# ============================================================
DEFAULT_CONFIG = {
    "BASE_URL": "http://192.168.8.1",
    "LOGIN": "ELF",
    "PASSWORD": "Morozko",
    "UPDATE_INTERVAL": 1.0,
    "SAVE_INTERVAL": 60,
    "GAP_THRESHOLD": 5.0,
    "AUTO_ZOOM_TIMEOUT": 300,
    "DEFAULT_VIEW_MINUTES": 5,
    "USE_OPENGL": True,
    "TOOLTIP_DELAY_MS": 1,
    "TOOLTIP_MAX_AGE_MS": 300,
    "ZOOM_FACTOR": 1.1,
    "MAX_CONSECUTIVE_FAILURES": 5,
    "MAX_POINTS_PER_DAY": 10000,
    "RECONNECT_INTERVAL": 10,
    "DPI": 300,
    "WEIGHT_RSRP": 0.35,
    "WEIGHT_SINR": 0.35,
    "WEIGHT_RSRQ": 0.20,
    "WEIGHT_RSSI": 0.10,
    "CHART_BACKGROUND_COLOR": "#1e1e1e",
    "CHART_AXIS_COLOR": "#ffffff",
    "CHART_GRID_COLOR": "#444444",
    "CHART_TITLE_COLOR": "#ffffff",
    # Новые параметры для статуса
    "STATUS_UPDATE_INTERVAL": 10.0,
    "STATUS_UPDATE_SYNC": False,
}


# ------------------------------------------------------------
#  КЛАСС ДЛЯ РАБОТЫ С КОНФИГУРАЦИЕЙ
# ------------------------------------------------------------
class ConfigManager:
    @staticmethod
    def load():
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                # Дополняем недостающие ключи значениями по умолчанию
                for k, v in DEFAULT_CONFIG.items():
                    if k not in data:
                        data[k] = v
                return data
            except:
                return DEFAULT_CONFIG.copy()
        else:
            return DEFAULT_CONFIG.copy()

    @staticmethod
    def save(config):
        try:
            with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
                json.dump(config, f, indent=4, ensure_ascii=False)
            return True
        except:
            return False


# Глобальный объект конфигурации (загружается при старте)
config = ConfigManager.load()

# Вытаскиваем значения в глобальные переменные для обратной совместимости
BASE_URL = config["BASE_URL"]
LOGIN = config["LOGIN"]
PASSWORD = config["PASSWORD"]
UPDATE_INTERVAL = config["UPDATE_INTERVAL"]
SAVE_INTERVAL = config["SAVE_INTERVAL"]
GAP_THRESHOLD = config["GAP_THRESHOLD"]
AUTO_ZOOM_TIMEOUT = config["AUTO_ZOOM_TIMEOUT"]
DEFAULT_VIEW_MINUTES = config["DEFAULT_VIEW_MINUTES"]
USE_OPENGL = config["USE_OPENGL"]
TOOLTIP_DELAY_MS = config["TOOLTIP_DELAY_MS"]
TOOLTIP_MAX_AGE_MS = config["TOOLTIP_MAX_AGE_MS"]
ZOOM_FACTOR = config["ZOOM_FACTOR"]
MAX_CONSECUTIVE_FAILURES = config["MAX_CONSECUTIVE_FAILURES"]
MAX_POINTS_PER_DAY = config["MAX_POINTS_PER_DAY"]
RECONNECT_INTERVAL = config["RECONNECT_INTERVAL"]
DPI = config["DPI"]
WEIGHT_RSRP = config["WEIGHT_RSRP"]
WEIGHT_SINR = config["WEIGHT_SINR"]
WEIGHT_RSRQ = config["WEIGHT_RSRQ"]
WEIGHT_RSSI = config["WEIGHT_RSSI"]
CHART_BACKGROUND_COLOR = config["CHART_BACKGROUND_COLOR"]
CHART_AXIS_COLOR = config["CHART_AXIS_COLOR"]
CHART_GRID_COLOR = config["CHART_GRID_COLOR"]
CHART_TITLE_COLOR = config["CHART_TITLE_COLOR"]


# ============================================================
#  ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ
# ============================================================
def get_resource_path(relative_path):
    try:
        base_path = sys._MEIPASS
    except AttributeError:
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)


# ============================================================
#  ВИДЖЕТ ИНДИКАТОРА УРОВНЯ СИГНАЛА (ПАЛОЧКИ)
# ============================================================
class SignalBarsWidget(QWidget):
    barChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.bars = 0
        self.setFixedSize(80, 30)
        self.setToolTip("Уровень сигнала")
        self.setStyleSheet("background-color: transparent;")

    def set_bars(self, count):
        count = max(0, min(5, count))
        if self.bars != count:
            self.bars = count
            self.barChanged.emit(count)
            self.repaint()

    def set_bars_from_percent(self, percent):
        if percent is None:
            bars = 0
        else:
            if percent <= 0:
                bars = 0
            elif percent < 20:
                bars = 1
            elif percent < 40:
                bars = 2
            elif percent < 60:
                bars = 3
            elif percent < 80:
                bars = 4
            else:
                bars = 5
        self.set_bars(bars)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        bar_width = 10
        bar_spacing = 2
        total_width = 5 * (bar_width + bar_spacing) - bar_spacing
        start_x = (self.width() - total_width) // 2
        bar_height = self.height() - 6

        for i in range(5):
            height = bar_height * (i + 1) / 5
            y = self.height() - 3 - height

            if i < self.bars:
                color = QColor(0, 180, 0)
            else:
                color = QColor(80, 80, 80)

            painter.setBrush(QBrush(color))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(
                int(start_x + i * (bar_width + bar_spacing)),
                int(y),
                bar_width,
                int(height),
                2, 2
            )


# ============================================================
#  КЛАССЫ ДЛЯ РАБОТЫ С ДАННЫМИ (ModemAPI, Database)
# ============================================================
class ModemAPI:
    def __init__(self, base_url, login=None, password=None):
        self.base_url = base_url
        self.login = login
        self.password = password
        self.session = requests.Session()
        self.session.headers.update({
            "X-Requested-With": "XMLHttpRequest",
            "User-Agent": "Mozilla/5.0"
        })
        self.csrf_token = None
        self.is_authenticated = False

    def _get_csrf_token(self):
        try:
            resp = self.session.get(f"{self.base_url}/html/home.html", timeout=5)
            if resp.status_code == 200:
                match = re.search(r'<meta name="csrf_token"\s+content="([^"]+)"', resp.text)
                if match:
                    self.csrf_token = match.group(1)
                return True
            return False
        except:
            return False

    def authenticate(self):
        if not self.login or not self.password:
            self.is_authenticated = True
            return True
        if not self._get_csrf_token():
            return False
        login_url = f"{self.base_url}/api/user/login"
        headers = {"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                   "X-Requested-With": "XMLHttpRequest"}
        if self.csrf_token:
            headers["__RequestVerificationToken"] = self.csrf_token
        data = {"username": self.login, "password": self.password}
        try:
            resp = self.session.post(login_url, data=data, headers=headers, timeout=5)
            if resp.status_code == 200 and resp.json().get("success"):
                self.is_authenticated = True
                return True
            return False
        except:
            return False

    def reauthenticate(self):
        self.is_authenticated = False
        self.csrf_token = None
        return self.authenticate()

    def _ensure_auth(self):
        if self.is_authenticated:
            return True
        if not self._get_csrf_token():
            return False
        test = self.session.get(f"{self.base_url}/api/device/signal", timeout=5)
        if test.status_code == 200 and '<error>' not in test.text:
            self.is_authenticated = True
            return True
        if self.login and self.password:
            return self.authenticate()
        self.is_authenticated = True
        return True

    def _get_xml(self, endpoint):
        if not self._ensure_auth():
            return None
        url = f"{self.base_url}{endpoint}"
        headers = {"X-Requested-With": "XMLHttpRequest"}
        if self.csrf_token:
            headers["__RequestVerificationToken"] = self.csrf_token
        try:
            resp = self.session.get(url, headers=headers, timeout=5)
            return resp.text if resp.status_code == 200 else None
        except:
            return None

    def _parse_xml(self, xml_str):
        if not xml_str:
            return {}
        try:
            root = ET.fromstring(xml_str)
            return {child.tag: child.text for child in root}
        except:
            return {}

    def get_signal(self):
        start_time = time.time()
        xml = self._get_xml("/api/device/signal")
        elapsed_ms = (time.time() - start_time) * 1000.0

        if not xml:
            return None, elapsed_ms
        data = self._parse_xml(xml)
        if not data:
            return None, elapsed_ms
        signal = {}
        for key in ('rssi', 'rsrp', 'sinr', 'rsrq'):
            if key in data:
                signal[key] = data[key]
        if 'sinr' not in signal and 'snr' in data:
            signal['sinr'] = data['snr']
        return (signal if signal else None), elapsed_ms

    # Метод получения информации об операторе (улучшенный парсинг)
    def get_plmn(self):
        """Получить информацию о текущем операторе (PLMN)."""
        if not self._ensure_auth():
            return None
        url = f"{self.base_url}/api/net/current-plmn"
        headers = {"X-Requested-With": "XMLHttpRequest"}
        if self.csrf_token:
            headers["__RequestVerificationToken"] = self.csrf_token
        try:
            resp = self.session.get(url, headers=headers, timeout=5)
            if resp.status_code == 200:
                return resp.text.strip()
            return None
        except:
            return None

    # УЛУЧШЕННЫЙ МЕТОД: получение статуса подключения (mobile data switch)
    def get_mobile_dataswitch(self):
        """Получить статус подключения к интернету (mobile data switch).
        Возвращает '1' если включено, '0' если выключено, иначе None.
        Поддерживает ответ в виде XML, plain text или любой строки, содержащей 0 или 1.
        """
        if not self._ensure_auth():
            return None
        url = f"{self.base_url}/api/dialup/mobile-dataswitch"
        headers = {"X-Requested-With": "XMLHttpRequest"}
        if self.csrf_token:
            headers["__RequestVerificationToken"] = self.csrf_token
        try:
            resp = self.session.get(url, headers=headers, timeout=5)
            if resp.status_code != 200:
                return None
            text = resp.text.strip()

            # Для отладки можно раскомментировать:
            # print(f"[DEBUG] mobile-dataswitch raw response: {repr(text)}")

            # Если ответ начинается с '<', пробуем парсить как XML
            if text.lstrip().startswith('<'):
                try:
                    root = ET.fromstring(text)
                    # Ищем теги, которые могут содержать статус
                    for tag in ['dataswitch', 'data_switch', 'switch', 'state', 'response', 'result']:
                        elem = root.find(tag)
                        if elem is not None and elem.text:
                            val = elem.text.strip()
                            if val in ('0', '1'):
                                return val
                    # Если не нашли по тегам, ищем любой тег с числом 0 или 1
                    for elem in root.iter():
                        if elem.text and elem.text.strip() in ('0', '1'):
                            return elem.text.strip()
                except ET.ParseError:
                    pass

            # Если не XML или парсинг не удался, ищем в тексте первую цифру 0 или 1
            match = re.search(r'[01]', text)
            if match:
                return match.group()
            return None
        except Exception as e:
            # print(f"[DEBUG] Exception in get_mobile_dataswitch: {e}")
            return None


class Database:
    def __init__(self, db_folder):
        self.db_folder = db_folder
        if not os.path.exists(db_folder):
            os.makedirs(db_folder)
        self.current_date = None
        self.current_conn = None
        self.current_cursor = None

    def _get_db_path(self, date_str):
        return os.path.join(self.db_folder, f"{date_str}.db")

    def _ensure_connection(self, date_str):
        if self.current_date == date_str and self.current_conn:
            return
        if self.current_conn:
            self.current_conn.close()
        db_path = self._get_db_path(date_str)
        self.current_conn = sqlite3.connect(db_path)
        self.current_conn.row_factory = sqlite3.Row
        self.current_cursor = self.current_conn.cursor()
        self.current_date = date_str
        for param in ('rssi', 'rsrp', 'sinr', 'rsrq'):
            self.current_cursor.execute(f'''
                CREATE TABLE IF NOT EXISTS {param} (
                    timestamp INTEGER PRIMARY KEY,
                    value REAL
                )
            ''')
        self.current_conn.commit()

    def save_batch(self, date_str, data_dict):
        if not data_dict:
            return
        self._ensure_connection(date_str)
        try:
            for param, points in data_dict.items():
                if points:
                    self.current_cursor.executemany(
                        f'INSERT OR REPLACE INTO {param} (timestamp, value) VALUES (?, ?)',
                        points
                    )
            self.current_conn.commit()
        except Exception as e:
            print(f"Ошибка сохранения в БД для {date_str}: {e}")

    def delete_older_than(self, date_str, timestamp_ms):
        self._ensure_connection(date_str)
        for param in ('rssi', 'rsrp', 'sinr', 'rsrq'):
            self.current_cursor.execute(f'DELETE FROM {param} WHERE timestamp < ?', (timestamp_ms,))
        self.current_conn.commit()

    def load_day_range(self, date_str, param, start_ms=None, end_ms=None, limit=MAX_POINTS_PER_DAY):
        self._ensure_connection(date_str)
        query = f'SELECT timestamp, value FROM {param}'
        conditions = []
        if start_ms is not None:
            conditions.append(f'timestamp >= {start_ms}')
        if end_ms is not None:
            conditions.append(f'timestamp <= {end_ms}')
        if conditions:
            query += ' WHERE ' + ' AND '.join(conditions)
        query += f' ORDER BY timestamp DESC LIMIT {limit}'
        self.current_cursor.execute(query)
        rows = self.current_cursor.fetchall()
        return [(row['timestamp'], row['value']) for row in reversed(rows)]

    def get_available_dates(self):
        dates = []
        for fname in os.listdir(self.db_folder):
            if fname.endswith('.db') and re.match(r'\d{4}-\d{2}-\d{2}\.db', fname):
                dates.append(fname[:-3])
        return sorted(dates)

    def close(self):
        if self.current_conn:
            self.current_conn.close()
            self.current_conn = None
            self.current_cursor = None
            self.current_date = None


# ============================================================
#  ФУНКЦИЯ ГЕНЕРАЦИИ ИЗОБРАЖЕНИЙ (ЗАПУСКАЕТСЯ В ОТДЕЛЬНОМ ПРОЦЕССЕ)
# ============================================================
def run_generation(db_folder, plots_folder, dpi=DPI):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.dates as mdates
    import sqlite3
    from datetime import datetime

    BG_COLOR = CHART_BACKGROUND_COLOR
    AXIS_COLOR = CHART_AXIS_COLOR
    GRID_COLOR = CHART_GRID_COLOR
    TITLE_COLOR = CHART_TITLE_COLOR

    def get_color_category(param, value):
        if value is None:
            return None
        try:
            numeric = float(value)
        except:
            return None
        if param == "rsrp":
            if numeric >= -80:
                return "green"
            elif numeric >= -100:
                return "orange"
            else:
                return "red"
        elif param == "rsrq":
            if numeric >= -10:
                return "green"
            elif numeric >= -15:
                return "orange"
            else:
                return "red"
        elif param == "sinr":
            if numeric >= 20:
                return "green"
            elif numeric >= 10:
                return "yellow"
            elif numeric >= 0:
                return "orange"
            else:
                return "red"
        elif param == "rssi":
            if numeric >= -65:
                return "green"
            elif numeric >= -85:
                return "orange"
            else:
                return "red"
        return None

    def get_color_name_for_category(category):
        if category == "green":
            return "green"
        elif category == "orange":
            return "orange"
        elif category == "red":
            return "red"
        elif category == "yellow":
            return "gold"
        return "gray"

    def generate_plot_for_day(date_str, db_path, plot_path):
        params = ['rssi', 'rsrp', 'sinr', 'rsrq']
        display_names = {
            'rssi': 'RSSI (дБм)',
            'rsrp': 'RSRP (дБм)',
            'sinr': 'SINR (дБ)',
            'rsrq': 'RSRQ (дБ)'
        }

        raw_data = {}
        for p in params:
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            try:
                cursor.execute(f'SELECT timestamp, value FROM {p} ORDER BY timestamp ASC')
                rows = cursor.fetchall()
            except sqlite3.OperationalError:
                rows = []
            conn.close()
            raw_data[p] = rows

        fig, axes = plt.subplots(2, 2, figsize=(14, 10), dpi=dpi)
        fig.patch.set_facecolor(BG_COLOR)
        fig.suptitle(f"Качество сигнала – {date_str}", fontsize=16, weight='bold', color=TITLE_COLOR)

        for idx, p in enumerate(params):
            ax = axes[idx // 2, idx % 2]
            ax.set_facecolor(BG_COLOR)
            ax.spines['bottom'].set_color(AXIS_COLOR)
            ax.spines['top'].set_color(AXIS_COLOR)
            ax.spines['left'].set_color(AXIS_COLOR)
            ax.spines['right'].set_color(AXIS_COLOR)
            ax.tick_params(colors=AXIS_COLOR)
            ax.xaxis.label.set_color(AXIS_COLOR)
            ax.yaxis.label.set_color(AXIS_COLOR)
            ax.title.set_color(TITLE_COLOR)

            rows = raw_data[p]

            if not rows:
                ax.text(0.5, 0.5, 'Нет данных', ha='center', va='center',
                        transform=ax.transAxes, fontsize=14, color=AXIS_COLOR)
                ax.set_title(display_names[p], fontsize=12)
                ax.grid(True, linestyle='--', alpha=0.3, color=GRID_COLOR)
                continue

            points = [(datetime.fromtimestamp(ts / 1000.0), val) for ts, val in rows]

            segments = []
            current_segment = [points[0]]
            current_color_cat = get_color_category(p, points[0][1])

            for i in range(1, len(points)):
                prev_time, prev_val = points[i - 1]
                curr_time, curr_val = points[i]
                diff_sec = (curr_time - prev_time).total_seconds()
                curr_color_cat = get_color_category(p, curr_val)

                if diff_sec > GAP_THRESHOLD or curr_color_cat != current_color_cat:
                    segments.append((current_segment, current_color_cat))
                    current_segment = [points[i - 1], points[i]] if diff_sec <= GAP_THRESHOLD else [points[i]]
                    current_color_cat = curr_color_cat
                else:
                    current_segment.append(points[i])

            if current_segment:
                segments.append((current_segment, current_color_cat))

            for seg, color_cat in segments:
                times = [pt[0] for pt in seg]
                values = [pt[1] for pt in seg]
                color = get_color_name_for_category(color_cat)
                ax.plot(times, values, color=color, linewidth=1.5, solid_capstyle='round')

            all_vals = [v for _, v in points]
            avg = sum(all_vals) / len(all_vals)
            mn = min(all_vals)
            mx = max(all_vals)
            ax.set_title(f"{display_names[p]}\nСр: {avg:.2f}  Мин: {mn:.2f}  Макс: {mx:.2f}",
                         fontsize=10, color=TITLE_COLOR)

            ax.grid(True, linestyle='--', alpha=0.4, color=GRID_COLOR)
            ax.set_xlabel('Время', color=AXIS_COLOR)
            ax.set_ylabel(display_names[p].split()[0], color=AXIS_COLOR)

            ax.xaxis.set_major_formatter(mdates.DateFormatter('%H:%M:%S'))
            ax.xaxis.set_major_locator(mdates.AutoDateLocator())
            ax.tick_params(axis='x', colors=AXIS_COLOR)
            ax.tick_params(axis='y', colors=AXIS_COLOR)
            # Явно настраиваем подписи времени для всех субплотов
            for ax in axes.flat:
                ax.xaxis.set_major_formatter(mdates.DateFormatter('%H:%M:%S'))
                ax.xaxis.set_major_locator(mdates.AutoDateLocator())
                ax.tick_params(axis='x', rotation=20, labelsize=8)
                for label in ax.get_xticklabels():
                    label.set_horizontalalignment('right')

        plt.tight_layout()
        plt.savefig(plot_path, dpi=dpi, bbox_inches='tight', facecolor=BG_COLOR)
        plt.close(fig)

    if not os.path.exists(plots_folder):
        os.makedirs(plots_folder)

    dates = []
    for fname in os.listdir(db_folder):
        if fname.endswith('.db') and re.match(r'\d{4}-\d{2}-\d{2}\.db', fname):
            dates.append(fname[:-3])
    dates.sort()

    today_str = datetime.now().strftime("%Y-%m-%d")
    created = 0
    skipped = 0

    for date_str in dates:
        if date_str == today_str:
            skipped += 1
            continue

        db_path = os.path.join(db_folder, f"{date_str}.db")
        if not os.path.exists(db_path):
            skipped += 1
            continue

        plot_path = os.path.join(plots_folder, f"{date_str}.png")
        if os.path.exists(plot_path):
            skipped += 1
            continue

        try:
            generate_plot_for_day(date_str, db_path, plot_path)
            created += 1
        except Exception as e:
            skipped += 1

    sys.stdout.write(f"CREATED={created}\n")
    sys.stdout.write(f"SKIPPED={skipped}\n")
    sys.stdout.flush()
    sys.exit(0)


# ============================================================
#  КЛАССЫ ДЛЯ РАБОТЫ С ПОТОКОМ ОПРОСА
# ============================================================
class ParseWorker(QObject):
    data_ready = Signal(dict, float)
    error_occurred = Signal(str)

    def __init__(self, api, interval):
        super().__init__()
        self.api = api
        self.interval = interval
        self.running = True

    def run(self):
        while self.running:
            try:
                signal, ping = self.api.get_signal()
                if signal:
                    self.data_ready.emit(signal, ping)
                else:
                    self.error_occurred.emit("Нет данных")
            except Exception as e:
                self.error_occurred.emit(str(e))
            QThread.msleep(int(self.interval * 1000))

    def stop(self):
        self.running = False


class ChartView(QChartView):
    zoomChanged = Signal(str, bool)
    userInteracted = Signal(str)
    xRangeChanged = Signal(str, 'long long', 'long long')

    def __init__(self, chart, param, parent=None):
        super().__init__(chart, parent)
        self.param = param
        self.setRubberBand(QChartView.NoRubberBand)
        self.setRenderHint(QPainter.Antialiasing, False)
        if USE_OPENGL:
            try:
                self.setRenderHint(QPainter.OpenGL, True)
            except:
                pass
        self.manual_zoom = False
        self.drag_start = None
        self.drag_start_x_min = None
        self.drag_start_x_max = None
        self.drag_start_y_min = None
        self.drag_start_y_max = None
        self.setMouseTracking(True)

        self._tooltip_timer = QTimer()
        self._tooltip_timer.setSingleShot(True)
        self._tooltip_timer.timeout.connect(self._show_tooltip)
        self._pending_tooltip_pos = None
        self._last_shown_time_ms = None

    def enterEvent(self, event):
        main = self.parent()
        while main and not isinstance(main, MainWindow):
            main = main.parent()
        if main and hasattr(main, 'show_param_description'):
            main.show_param_description(self.param)
        super().enterEvent(event)

    def leaveEvent(self, event):
        main = self.parent()
        while main and not isinstance(main, MainWindow):
            main = main.parent()
        if main and hasattr(main, 'clear_param_description'):
            main.clear_param_description()
        QToolTip.hideText()
        self._tooltip_timer.stop()
        self._pending_tooltip_pos = None
        self._last_shown_time_ms = None
        super().leaveEvent(event)

    def _show_tooltip(self):
        if self._pending_tooltip_pos is None:
            return
        pos = self._pending_tooltip_pos
        chart = self.chart()
        point = chart.mapToValue(pos)
        if point is None:
            return

        main_window = self.parent()
        while main_window and not isinstance(main_window, MainWindow):
            main_window = main_window.parent()

        if main_window and hasattr(main_window, 'get_nearest_point'):
            nearest = main_window.get_nearest_point(self.param, point.x())
            if nearest:
                ts_ms, val = nearest
                dt = QDateTime.fromMSecsSinceEpoch(ts_ms)
                if self._last_shown_time_ms is None or abs(ts_ms - self._last_shown_time_ms) > 500:
                    self._last_shown_time_ms = ts_ms
                    text = f"{dt.toString('yyyy-MM-dd hh:mm:ss')}\n{main_window.display_names[self.param]}: {val:.2f}"
                    QToolTip.showText(QCursor.pos(), text, self)

    def wheelEvent(self, event):
        factor = ZOOM_FACTOR
        zoom_in = event.angleDelta().y() > 0

        chart = self.chart()
        axes = chart.axes(Qt.Horizontal)
        if not axes:
            event.accept()
            return

        axis_x = axes[0]
        min_x = axis_x.min().toMSecsSinceEpoch()
        max_x = axis_x.max().toMSecsSinceEpoch()
        if min_x == max_x:
            event.accept()
            return

        center = (min_x + max_x) // 2
        half_range = (max_x - min_x) // 2

        if zoom_in:
            new_half_range = max(half_range / factor, 1000)
        else:
            new_half_range = half_range * factor

        max_half_range = 12 * 3600 * 1000
        if new_half_range > max_half_range:
            new_half_range = max_half_range

        new_min = center - new_half_range
        new_max = center + new_half_range

        axis_x.setRange(QDateTime.fromMSecsSinceEpoch(int(new_min)),
                        QDateTime.fromMSecsSinceEpoch(int(new_max)))

        self.manual_zoom = True
        self.zoomChanged.emit(self.param, True)
        self.userInteracted.emit(self.param)
        self._emit_x_range()
        event.accept()

    def _emit_x_range(self):
        chart = self.chart()
        axes = chart.axes(Qt.Horizontal)
        if axes:
            ax_x = axes[0]
            min_ms = ax_x.min().toMSecsSinceEpoch()
            max_ms = ax_x.max().toMSecsSinceEpoch()
            self.xRangeChanged.emit(self.param, min_ms, max_ms)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drag_start = event.position()
            chart = self.chart()
            x_axes = chart.axes(Qt.Horizontal)
            y_axes = chart.axes(Qt.Vertical)
            if x_axes and y_axes:
                ax_x = x_axes[0]
                ax_y = y_axes[0]
                self.drag_start_x_min = ax_x.min().toMSecsSinceEpoch()
                self.drag_start_x_max = ax_x.max().toMSecsSinceEpoch()
                self.drag_start_y_min = ax_y.min()
                self.drag_start_y_max = ax_y.max()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (event.buttons() & Qt.LeftButton) and self.drag_start is None:
            super().mouseMoveEvent(event)
            return

        if self.drag_start is not None:
            chart = self.chart()
            x_axes = chart.axes(Qt.Horizontal)
            y_axes = chart.axes(Qt.Vertical)
            if not x_axes or not y_axes:
                return
            ax_x = x_axes[0]
            ax_y = y_axes[0]

            dx = event.position().x() - self.drag_start.x()
            dy = event.position().y() - self.drag_start.y()

            width = self.width()
            height = self.height()
            if width <= 0 or height <= 0:
                return

            x_range = self.drag_start_x_max - self.drag_start_x_min
            y_range = self.drag_start_y_max - self.drag_start_y_min

            x_shift = x_range * (dx / width)
            y_shift = y_range * (dy / height)

            new_min_x = self.drag_start_x_min - x_shift
            new_max_x = self.drag_start_x_max - x_shift
            new_min_y = self.drag_start_y_min + y_shift
            new_max_y = self.drag_start_y_max + y_shift

            ax_x.setRange(QDateTime.fromMSecsSinceEpoch(int(new_min_x)),
                          QDateTime.fromMSecsSinceEpoch(int(new_max_x)))
            ax_y.setRange(new_min_y, new_max_y)

            self.drag_start = event.position()
            self.drag_start_x_min = new_min_x
            self.drag_start_x_max = new_max_x
            self.drag_start_y_min = new_min_y
            self.drag_start_y_max = new_max_y

            self.manual_zoom = True
            self.zoomChanged.emit(self.param, True)
            self.userInteracted.emit(self.param)
            self._emit_x_range()
            super().mouseMoveEvent(event)
            return

        self._pending_tooltip_pos = event.position()
        self._tooltip_timer.start(TOOLTIP_DELAY_MS)

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drag_start = None
            self.drag_start_x_min = None
            self.drag_start_x_max = None
            self.drag_start_y_min = None
            self.drag_start_y_max = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        self.chart().zoomReset()
        self.manual_zoom = False
        self.zoomChanged.emit(self.param, False)
        self.userInteracted.emit(self.param)
        self._emit_x_range()
        event.accept()


# ============================================================
#  ГЛАВНОЕ ОКНО (С ТРЁМЯ ВКЛАДКАМИ)
# ============================================================
class MainWindow(QMainWindow):
    def __init__(self, api, db):
        super().__init__()
        self.api = api
        self.db = db
        self.setWindowTitle("ELF Modem Graph - График уровней сигнала HUAWEI HiLink модема.")
        self.setMinimumSize(800, 600)

        # --- Загружаем конфигурацию ---
        self.config = ConfigManager.load()
        self.apply_config_to_globals()

        # --- Для генерации через QProcess ---
        self.gen_process = None
        self.gen_output_buffer = ""

        # --- Переменные для хранения текущего оператора и статуса подключения ---
        self.current_operator = "--"
        self.current_connection_status = "--"

        # --- Системный трей ---
        self.tray_icon = QSystemTrayIcon(self)
        self.tray_icon.setToolTip("Модем: ожидание данных...")
        self.update_tray_icon(0, {})
        self.tray_icon.activated.connect(self.tray_icon_activated)

        tray_menu = QMenu()
        show_action = tray_menu.addAction("Показать/Скрыть")
        show_action.triggered.connect(self.toggle_window)
        tray_menu.addSeparator()
        quit_action = tray_menu.addAction("Выход")
        quit_action.triggered.connect(self.quit_app)
        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.show()

        # --- Центральный виджет с вкладками ---
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)

        self.tab_widget = QTabWidget()
        main_layout.addWidget(self.tab_widget)

        # ------------------------------------------------------------
        # ВКЛАДКА 1: ГРАФИКИ И СТАТУСЫ
        # ------------------------------------------------------------
        self.tab_graphs = QWidget()
        self.tab_widget.addTab(self.tab_graphs, "Графики и статусы")

        graphs_layout = QVBoxLayout(self.tab_graphs)
        graphs_layout.setContentsMargins(5, 5, 5, 5)

        # Верхняя панель (без Gen)
        top_panel = QHBoxLayout()
        top_panel.addWidget(QLabel("Дата:"))
        self.date_combo = QComboBox()
        self.date_combo.setMinimumWidth(120)
        self.date_combo.currentTextChanged.connect(self.on_date_changed)
        top_panel.addWidget(self.date_combo)
        self.btn_today = QPushButton("Сегодня")
        self.btn_today.clicked.connect(self.go_to_today)
        top_panel.addWidget(self.btn_today)
        top_panel.addStretch()

        # Кнопка Sync (исправленная)
        self.sync_enabled = False
        self.sync_button = QPushButton("🔓 Sync")
        self.sync_button.setToolTip("Включить/отключить синхронизацию масштаба по оси X")
        self.sync_button.clicked.connect(self.toggle_sync)
        self.update_sync_button_style()
        top_panel.addWidget(self.sync_button)

        self.ping_label = QLabel("Пинг: -- мс")
        self.ping_label.setStyleSheet("font-size: 10pt; color: #cccccc;")
        self.ping_label.setFixedWidth(100)
        top_panel.addWidget(self.ping_label)

        # НОВАЯ МЕТКА СТАТУСА ПОДКЛЮЧЕНИЯ (между пингом и оператором)
        self.connection_label = QLabel("--")
        self.connection_label.setStyleSheet("font-size: 10pt; color: #cccccc;")
        self.connection_label.setMinimumWidth(80)  # фиксируем минимальную ширину, чтобы не растягивался
        self.connection_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.connection_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        top_panel.addWidget(self.connection_label)

        # Метка для отображения оператора
        self.operator_label = QLabel("--")
        self.operator_label.setStyleSheet("font-size: 10pt; color: #cccccc;")
        self.operator_label.setMinimumWidth(120)
        self.operator_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.operator_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        top_panel.addWidget(self.operator_label)

        self.signal_bars = SignalBarsWidget()
        top_panel.addWidget(self.signal_bars)

        self.percent_label = QLabel("0%")
        self.percent_label.setStyleSheet("font-size: 10pt; color: #cccccc;")
        self.percent_label.setFixedWidth(40)
        top_panel.addWidget(self.percent_label)

        graphs_layout.addLayout(top_panel)

        # Сетка графиков
        self.grid_layout = QGridLayout()
        graphs_layout.addLayout(self.grid_layout)

        # Информационная строка
        self.info_label = QLabel("Наведите курсор на график для получения справки")
        self.info_label.setStyleSheet("""
            background-color: #2a2a2a;
            color: #cccccc;
            padding: 8px;
            border-top: 1px solid #444444;
        """)
        self.info_label.setWordWrap(True)
        self.info_label.setAlignment(Qt.AlignCenter)
        self.info_label.setMaximumHeight(70)
        graphs_layout.addWidget(self.info_label)

        # ------------------------------------------------------------
        # ВКЛАДКА 2: ГЕНЕРАТОР
        # ------------------------------------------------------------
        self.tab_generator = QWidget()
        self.tab_widget.addTab(self.tab_generator, "Генератор")

        gen_layout = QVBoxLayout(self.tab_generator)
        gen_layout.setAlignment(Qt.AlignTop)
        gen_layout.setSpacing(15)

        # Кнопка Gen
        self.btn_gen = QPushButton("Сгенерировать изображения")
        self.btn_gen.setFixedHeight(40)
        self.btn_gen.clicked.connect(self.generate_plots)
        gen_layout.addWidget(self.btn_gen)

        # Информация о генерации
        self.gen_info_label = QLabel("Готов к генерации")
        self.gen_info_label.setStyleSheet("font-size: 12pt; color: #cccccc;")
        gen_layout.addWidget(self.gen_info_label)

        # Кнопка открыть папку
        self.btn_open_folder = QPushButton("Открыть папку с изображениями")
        self.btn_open_folder.clicked.connect(self.open_plots_folder)
        gen_layout.addWidget(self.btn_open_folder)

        gen_layout.addStretch()

        # ------------------------------------------------------------
        # ВКЛАДКА 3: НАСТРОЙКИ
        # ------------------------------------------------------------
        self.tab_settings = QWidget()
        self.tab_widget.addTab(self.tab_settings, "Настройки")

        settings_layout = QVBoxLayout(self.tab_settings)
        settings_layout.setAlignment(Qt.AlignTop)
        settings_layout.setSpacing(10)

        # Группа основных параметров
        group_main = QGroupBox("Основные параметры")
        form_main = QFormLayout()
        self.edit_base_url = QLineEdit()
        self.edit_login = QLineEdit()
        self.edit_password = QLineEdit()
        self.edit_password.setEchoMode(QLineEdit.Password)
        self.edit_update_interval = QDoubleSpinBox()
        self.edit_update_interval.setRange(0.1, 60.0)
        self.edit_update_interval.setSingleStep(0.1)
        self.edit_save_interval = QSpinBox()
        self.edit_save_interval.setRange(10, 3600)
        self.edit_save_interval.setSuffix(" сек")
        self.edit_gap_threshold = QDoubleSpinBox()
        self.edit_gap_threshold.setRange(0.1, 60.0)
        self.edit_gap_threshold.setSingleStep(0.5)
        self.edit_gap_threshold.setSuffix(" сек")
        self.edit_auto_zoom_timeout = QSpinBox()
        self.edit_auto_zoom_timeout.setRange(30, 3600)
        self.edit_auto_zoom_timeout.setSuffix(" сек")
        self.edit_default_view_minutes = QSpinBox()
        self.edit_default_view_minutes.setRange(1, 1440)
        self.edit_default_view_minutes.setSuffix(" мин")
        self.edit_zoom_factor = QDoubleSpinBox()
        self.edit_zoom_factor.setRange(1.01, 2.0)
        self.edit_zoom_factor.setSingleStep(0.01)
        self.edit_max_failures = QSpinBox()
        self.edit_max_failures.setRange(1, 100)
        self.edit_reconnect_interval = QSpinBox()
        self.edit_reconnect_interval.setRange(5, 300)
        self.edit_reconnect_interval.setSuffix(" сек")
        self.edit_dpi = QSpinBox()
        self.edit_dpi.setRange(72, 1200)
        self.edit_use_opengl = QCheckBox("Использовать OpenGL (ускорение)")

        form_main.addRow("URL модема:", self.edit_base_url)
        form_main.addRow("Логин:", self.edit_login)
        form_main.addRow("Пароль:", self.edit_password)
        form_main.addRow("Интервал опроса (сек):", self.edit_update_interval)
        form_main.addRow("Интервал сохранения (сек):", self.edit_save_interval)
        form_main.addRow("Порог разрыва (сек):", self.edit_gap_threshold)
        form_main.addRow("Таймаут авто-зума (сек):", self.edit_auto_zoom_timeout)
        form_main.addRow("Вид по умолчанию (мин):", self.edit_default_view_minutes)
        form_main.addRow("Коэффициент зума:", self.edit_zoom_factor)
        form_main.addRow("Макс. ошибок до разрыва:", self.edit_max_failures)
        form_main.addRow("Интервал реконнекта (сек):", self.edit_reconnect_interval)
        form_main.addRow("DPI для изображений:", self.edit_dpi)
        form_main.addRow(self.edit_use_opengl)

        group_main.setLayout(form_main)
        settings_layout.addWidget(group_main)

        # Группа весов для качества
        group_weights = QGroupBox("Веса для расчёта качества (сумма = 1)")
        form_weights = QFormLayout()
        self.edit_w_rsrp = QDoubleSpinBox()
        self.edit_w_rsrp.setRange(0.0, 1.0)
        self.edit_w_rsrp.setSingleStep(0.05)
        self.edit_w_sinr = QDoubleSpinBox()
        self.edit_w_sinr.setRange(0.0, 1.0)
        self.edit_w_sinr.setSingleStep(0.05)
        self.edit_w_rsrq = QDoubleSpinBox()
        self.edit_w_rsrq.setRange(0.0, 1.0)
        self.edit_w_rsrq.setSingleStep(0.05)
        self.edit_w_rssi = QDoubleSpinBox()
        self.edit_w_rssi.setRange(0.0, 1.0)
        self.edit_w_rssi.setSingleStep(0.05)

        form_weights.addRow("RSRP:", self.edit_w_rsrp)
        form_weights.addRow("SINR:", self.edit_w_sinr)
        form_weights.addRow("RSRQ:", self.edit_w_rsrq)
        form_weights.addRow("RSSI:", self.edit_w_rssi)

        group_weights.setLayout(form_weights)
        settings_layout.addWidget(group_weights)

        # --- НОВАЯ ГРУППА: Обновление статуса ---
        group_status = QGroupBox("Обновление статуса (оператор / подключение)")
        form_status = QFormLayout()
        self.check_status_sync = QCheckBox("Синхронно с основным опросом")
        self.edit_status_interval = QDoubleSpinBox()
        self.edit_status_interval.setRange(0.5, 300.0)
        self.edit_status_interval.setSingleStep(0.5)
        self.edit_status_interval.setSuffix(" сек")
        self.edit_status_interval.setEnabled(not self.check_status_sync.isChecked())
        self.check_status_sync.toggled.connect(
            lambda checked: self.edit_status_interval.setEnabled(not checked)
        )

        form_status.addRow(self.check_status_sync)
        form_status.addRow("Интервал (если не синхр.):", self.edit_status_interval)
        group_status.setLayout(form_status)
        settings_layout.addWidget(group_status)

        # Кнопки "Применить" и "Сбросить"
        btn_layout = QHBoxLayout()
        self.btn_apply = QPushButton("Применить настройки")
        self.btn_apply.clicked.connect(self.apply_settings)
        self.btn_reset = QPushButton("Сбросить к умолчаниям")
        self.btn_reset.clicked.connect(self.reset_settings)
        btn_layout.addWidget(self.btn_apply)
        btn_layout.addWidget(self.btn_reset)
        settings_layout.addLayout(btn_layout)
        settings_layout.addStretch()

        # Заполняем поля настроек текущими значениями
        self.load_settings_to_ui()

        # ------------------------------------------------------------
        # ИНИЦИАЛИЗАЦИЯ ГРАФИКОВ И ДАННЫХ
        # ------------------------------------------------------------
        self.params = ['rssi', 'rsrp', 'sinr', 'rsrq']
        self.display_names = {
            'rssi': 'RSSI (dBm)',
            'rsrp': 'RSRP (dBm)',
            'sinr': 'SINR (dB)',
            'rsrq': 'RSRQ (dB)'
        }
        self.data = {p: [] for p in self.params}
        self.series_lists = {p: [] for p in self.params}
        self.charts = {}
        self.views = {}
        self.axis_x = {}
        self.axis_y = {}
        self.manual_zoom = {p: False for p in self.params}
        self.last_values = {p: None for p in self.params}
        self.pending_db_data = {p: [] for p in self.params}
        self.current_date_str = None
        self.consecutive_failures = 0
        self.buffer_today_data = {p: [] for p in self.params}
        self.stats_labels = {}

        self.descriptions = {
            'rssi': (
                "RSSI (Received Signal Strength Indicator) – индикатор уровня принимаемого сигнала. "
                "Показывает общую мощность сигнала, включая шумы и помехи. "
                "Чем выше значение (ближе к 0), тем лучше. Обычный диапазон: от -100 до -50 дБм."
            ),
            'rsrp': (
                "RSRP (Reference Signal Received Power) – мощность опорного сигнала. "
                "Измеряет мощность сигнала от базовой станции, исключая шумы. "
                "Является основным показателем покрытия. Чем выше (ближе к 0), тем лучше. "
                "Обычный диапазон: от -120 до -50 дБм."
            ),
            'sinr': (
                "SINR (Signal-to-Interference-plus-Noise Ratio) – отношение сигнал/(шум+помехи). "
                "Отражает качество сигнала с учётом помех. Чем выше, тем лучше. "
                "Обычный диапазон: от -5 до 30 дБ."
            ),
            'rsrq': (
                "RSRQ (Reference Signal Received Quality) – качество опорного сигнала. "
                "Учитывает уровень помех и загрузку сети. Чем выше (ближе к 0), тем лучше. "
                "Обычный диапазон: от -20 до -5 дБ."
            )
        }

        self.zoom_timers = {p: QTimer() for p in self.params}
        for p in self.params:
            self.zoom_timers[p].setSingleShot(True)
            self.zoom_timers[p].timeout.connect(lambda param=p: self.restore_auto_zoom(param))

        self.reconnect_timer = QTimer()
        self.reconnect_timer.timeout.connect(self.try_reconnect)

        # Создаём графики
        row, col = 0, 0
        for param in self.params:
            container = QVBoxLayout()
            container.setSpacing(2)

            chart = QChart()
            chart.setTitle(self.display_names[param])
            chart.legend().hide()
            chart.setAnimationOptions(QChart.NoAnimation)

            chart.setBackgroundBrush(QBrush(QColor(CHART_BACKGROUND_COLOR)))
            chart.setPlotAreaBackgroundBrush(QBrush(QColor(CHART_BACKGROUND_COLOR)))
            chart.setPlotAreaBackgroundVisible(True)

            title_font = chart.titleFont()
            title_font.setPointSize(10)
            chart.setTitleFont(title_font)
            chart.setTitleBrush(QBrush(QColor(CHART_TITLE_COLOR)))

            axis_x = QDateTimeAxis()
            axis_x.setFormat("hh:mm:ss")
            axis_x.setTitleBrush(QBrush(QColor(CHART_AXIS_COLOR)))
            axis_x.setLabelsColor(QColor(CHART_AXIS_COLOR))
            axis_x.setGridLineColor(QColor(CHART_GRID_COLOR))
            chart.addAxis(axis_x, Qt.AlignBottom)

            axis_y = QValueAxis()
            axis_y.setLabelsColor(QColor(CHART_AXIS_COLOR))
            axis_y.setGridLineColor(QColor(CHART_GRID_COLOR))
            chart.addAxis(axis_y, Qt.AlignLeft)

            view = ChartView(chart, param)
            view.setMinimumSize(300, 150)
            view.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            view.zoomChanged.connect(self.on_zoom_changed)
            view.userInteracted.connect(self.on_user_interacted)
            view.xRangeChanged.connect(self.on_x_range_changed)

            container.addWidget(view)

            stats_label = QLabel("Ср: -- | Мин: -- | Макс: -- | Мед: --")
            stats_label.setStyleSheet("font-size: 10pt; color: #cccccc; background-color: transparent;")
            stats_label.setAlignment(Qt.AlignCenter)
            stats_label.setMaximumHeight(25)
            container.addWidget(stats_label)

            wrapper = QWidget()
            wrapper.setLayout(container)
            self.grid_layout.addWidget(wrapper, row, col)

            col += 1
            if col > 1:
                col = 0
                row += 1

            self.charts[param] = chart
            self.views[param] = view
            self.axis_x[param] = axis_x
            self.axis_y[param] = axis_y
            self.stats_labels[param] = stats_label

        # Загружаем данные сегодняшнего дня
        self.update_date_list()
        today = QDateTime.currentDateTime().toString("yyyy-MM-dd")
        idx = self.date_combo.findText(today)
        if idx >= 0:
            self.date_combo.setCurrentIndex(idx)
        else:
            self.date_combo.addItem(today)
            self.date_combo.setCurrentText(today)

        self.load_day_data(self.current_date_str)

        # Запускаем поток опроса
        self.start_worker()

        # Таймеры сохранения и проверки дня
        self.save_timer = QTimer()
        self.save_timer.timeout.connect(self.save_to_db)
        self.save_timer.start(int(self.config["SAVE_INTERVAL"] * 1000))

        self.day_check_timer = QTimer()
        self.day_check_timer.timeout.connect(self.check_day_change)
        self.day_check_timer.start(60000)

        self.buffer_save_timer = QTimer()
        self.buffer_save_timer.timeout.connect(self.flush_today_buffer)
        self.buffer_save_timer.start(int(self.config["SAVE_INTERVAL"] * 1000))

        # --- Таймер обновления статуса (новый) ---
        self.status_timer = QTimer()
        self.status_timer.timeout.connect(self.update_network_info)
        self.setup_status_timer()  # настраиваем согласно конфигу

        # Первое обновление статуса
        self.update_network_info()

        # Подключение очистки при завершении
        QApplication.instance().aboutToQuit.connect(self.cleanup)

    # ---------- Методы для работы с конфигурацией ----------
    def apply_config_to_globals(self):
        """Обновляет глобальные переменные из self.config"""
        global BASE_URL, LOGIN, PASSWORD, UPDATE_INTERVAL, SAVE_INTERVAL
        global GAP_THRESHOLD, AUTO_ZOOM_TIMEOUT, DEFAULT_VIEW_MINUTES, USE_OPENGL
        global TOOLTIP_DELAY_MS, TOOLTIP_MAX_AGE_MS, ZOOM_FACTOR
        global MAX_CONSECUTIVE_FAILURES, RECONNECT_INTERVAL, DPI
        global WEIGHT_RSRP, WEIGHT_SINR, WEIGHT_RSRQ, WEIGHT_RSSI
        global CHART_BACKGROUND_COLOR, CHART_AXIS_COLOR, CHART_GRID_COLOR, CHART_TITLE_COLOR

        BASE_URL = self.config["BASE_URL"]
        LOGIN = self.config["LOGIN"]
        PASSWORD = self.config["PASSWORD"]
        UPDATE_INTERVAL = self.config["UPDATE_INTERVAL"]
        SAVE_INTERVAL = self.config["SAVE_INTERVAL"]
        GAP_THRESHOLD = self.config["GAP_THRESHOLD"]
        AUTO_ZOOM_TIMEOUT = self.config["AUTO_ZOOM_TIMEOUT"]
        DEFAULT_VIEW_MINUTES = self.config["DEFAULT_VIEW_MINUTES"]
        USE_OPENGL = self.config["USE_OPENGL"]
        TOOLTIP_DELAY_MS = self.config["TOOLTIP_DELAY_MS"]
        TOOLTIP_MAX_AGE_MS = self.config["TOOLTIP_MAX_AGE_MS"]
        ZOOM_FACTOR = self.config["ZOOM_FACTOR"]
        MAX_CONSECUTIVE_FAILURES = self.config["MAX_CONSECUTIVE_FAILURES"]
        RECONNECT_INTERVAL = self.config["RECONNECT_INTERVAL"]
        DPI = self.config["DPI"]
        WEIGHT_RSRP = self.config["WEIGHT_RSRP"]
        WEIGHT_SINR = self.config["WEIGHT_SINR"]
        WEIGHT_RSRQ = self.config["WEIGHT_RSRQ"]
        WEIGHT_RSSI = self.config["WEIGHT_RSSI"]
        CHART_BACKGROUND_COLOR = self.config["CHART_BACKGROUND_COLOR"]
        CHART_AXIS_COLOR = self.config["CHART_AXIS_COLOR"]
        CHART_GRID_COLOR = self.config["CHART_GRID_COLOR"]
        CHART_TITLE_COLOR = self.config["CHART_TITLE_COLOR"]

    def load_settings_to_ui(self):
        """Заполняет поля вкладки настроек из self.config"""
        self.edit_base_url.setText(self.config["BASE_URL"])
        self.edit_login.setText(self.config["LOGIN"])
        self.edit_password.setText(self.config["PASSWORD"])
        self.edit_update_interval.setValue(self.config["UPDATE_INTERVAL"])
        self.edit_save_interval.setValue(self.config["SAVE_INTERVAL"])
        self.edit_gap_threshold.setValue(self.config["GAP_THRESHOLD"])
        self.edit_auto_zoom_timeout.setValue(self.config["AUTO_ZOOM_TIMEOUT"])
        self.edit_default_view_minutes.setValue(self.config["DEFAULT_VIEW_MINUTES"])
        self.edit_zoom_factor.setValue(self.config["ZOOM_FACTOR"])
        self.edit_max_failures.setValue(self.config["MAX_CONSECUTIVE_FAILURES"])
        self.edit_reconnect_interval.setValue(self.config["RECONNECT_INTERVAL"])
        self.edit_dpi.setValue(self.config["DPI"])
        self.edit_use_opengl.setChecked(self.config["USE_OPENGL"])
        self.edit_w_rsrp.setValue(self.config["WEIGHT_RSRP"])
        self.edit_w_sinr.setValue(self.config["WEIGHT_SINR"])
        self.edit_w_rsrq.setValue(self.config["WEIGHT_RSRQ"])
        self.edit_w_rssi.setValue(self.config["WEIGHT_RSSI"])
        # Новые поля статуса
        self.check_status_sync.setChecked(self.config["STATUS_UPDATE_SYNC"])
        self.edit_status_interval.setValue(self.config["STATUS_UPDATE_INTERVAL"])
        self.edit_status_interval.setEnabled(not self.config["STATUS_UPDATE_SYNC"])

    def apply_settings(self):
        """Применяет изменения из UI, перезапускает необходимые компоненты"""
        # Считываем из UI
        self.config["BASE_URL"] = self.edit_base_url.text().strip()
        self.config["LOGIN"] = self.edit_login.text().strip()
        self.config["PASSWORD"] = self.edit_password.text().strip()
        self.config["UPDATE_INTERVAL"] = self.edit_update_interval.value()
        self.config["SAVE_INTERVAL"] = self.edit_save_interval.value()
        self.config["GAP_THRESHOLD"] = self.edit_gap_threshold.value()
        self.config["AUTO_ZOOM_TIMEOUT"] = self.edit_auto_zoom_timeout.value()
        self.config["DEFAULT_VIEW_MINUTES"] = self.edit_default_view_minutes.value()
        self.config["ZOOM_FACTOR"] = self.edit_zoom_factor.value()
        self.config["MAX_CONSECUTIVE_FAILURES"] = self.edit_max_failures.value()
        self.config["RECONNECT_INTERVAL"] = self.edit_reconnect_interval.value()
        self.config["DPI"] = self.edit_dpi.value()
        self.config["USE_OPENGL"] = self.edit_use_opengl.isChecked()
        self.config["WEIGHT_RSRP"] = self.edit_w_rsrp.value()
        self.config["WEIGHT_SINR"] = self.edit_w_sinr.value()
        self.config["WEIGHT_RSRQ"] = self.edit_w_rsrq.value()
        self.config["WEIGHT_RSSI"] = self.edit_w_rssi.value()
        # Новые настройки статуса
        self.config["STATUS_UPDATE_SYNC"] = self.check_status_sync.isChecked()
        self.config["STATUS_UPDATE_INTERVAL"] = self.edit_status_interval.value()

        # Сохраняем в файл
        if ConfigManager.save(self.config):
            QMessageBox.information(self, "Успешно", "Настройки сохранены и применены.")
        else:
            QMessageBox.warning(self, "Ошибка", "Не удалось сохранить настройки.")

        # Обновляем глобальные переменные
        self.apply_config_to_globals()

        # Перезапускаем рабочий поток, если изменился интервал
        if self.worker.interval != self.config["UPDATE_INTERVAL"]:
            self.restart_worker()

        # Перезапускаем таймер сохранения
        self.save_timer.stop()
        self.save_timer.start(int(self.config["SAVE_INTERVAL"] * 1000))
        self.buffer_save_timer.stop()
        self.buffer_save_timer.start(int(self.config["SAVE_INTERVAL"] * 1000))

        # Настраиваем таймер статуса
        self.setup_status_timer()

        # Если изменился порог разрыва или веса, перестраиваем графики
        self.rebuild_all_series()
        for param in self.params:
            chart = self.charts[param]
            for series in self.series_lists[param]:
                chart.addSeries(series)
                series.attachAxis(self.axis_x[param])
                series.attachAxis(self.axis_y[param])
            if not self.sync_enabled:
                self.auto_fit_axes(param)
            else:
                self.adjust_y_only(param)
            chart.update()
            self.update_stats_for_param(param)
            if self.last_values[param] is not None:
                self.update_chart_title(param, self.last_values[param])

        # Обновляем процент качества
        self.update_percent_display(self.last_values)

    def reset_settings(self):
        """Сбрасывает настройки к значениям по умолчанию"""
        self.config = DEFAULT_CONFIG.copy()
        ConfigManager.save(self.config)
        self.apply_config_to_globals()
        self.load_settings_to_ui()
        QMessageBox.information(self, "Сброс", "Настройки сброшены к умолчаниям.")
        # Применяем сброс
        self.apply_settings()

    def setup_status_timer(self):
        """Настраивает таймер обновления статуса в зависимости от настроек."""
        if self.config["STATUS_UPDATE_SYNC"]:
            self.status_timer.stop()
        else:
            interval_ms = int(self.config["STATUS_UPDATE_INTERVAL"] * 1000)
            if interval_ms > 0:
                self.status_timer.start(interval_ms)
            else:
                self.status_timer.stop()

    # ---------- Методы для работы с потоком опроса ----------
    def start_worker(self):
        """Запускает поток опроса с текущим интервалом"""
        self.worker_thread = QThread()
        self.worker = ParseWorker(self.api, self.config["UPDATE_INTERVAL"])
        self.worker.moveToThread(self.worker_thread)
        self.worker.data_ready.connect(self.update_data)
        self.worker.error_occurred.connect(self.show_error)
        self.worker_thread.started.connect(self.worker.run)
        self.worker_thread.start()

    def restart_worker(self):
        """Останавливает текущий поток и запускает новый с новым интервалом"""
        if hasattr(self, 'worker'):
            self.worker.stop()
        if hasattr(self, 'worker_thread'):
            self.worker_thread.quit()
            self.worker_thread.wait()
        self.start_worker()

    # ---------- Методы для работы с треем ----------
    def update_tray_icon(self, bars, values, percent=None):
        pixmap = QPixmap(32, 32)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)

        bar_width = 4
        bar_spacing = 1
        total_width = 5 * (bar_width + bar_spacing) - bar_spacing
        start_x = (32 - total_width) // 2
        bar_height = 20
        for i in range(5):
            height = bar_height * (i + 1) / 5
            y = 32 - 2 - height
            if i < bars:
                color = QColor(0, 180, 0)
            else:
                color = QColor(80, 80, 80)
            painter.setBrush(QBrush(color))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(
                int(start_x + i * (bar_width + bar_spacing)),
                int(y),
                bar_width,
                int(height),
                1, 1
            )
        painter.end()
        self.tray_icon.setIcon(QIcon(pixmap))

        if percent is None:
            percent = self.compute_quality_percent(values)
            if percent is None:
                percent = 0
        percent = int(percent)

        # Формируем подсказку: оператор, статус (только слово), качество, параметры
        tooltip = f"{self.current_operator}\n"
        tooltip += f"{self.current_connection_status}\n"  # только статус, без "Подключение:"
        tooltip += f"Качество: {percent}%\n"
        for key in ['rssi', 'rsrp', 'sinr', 'rsrq']:
            val = values.get(key)
            if val is not None:
                unit = "дБм" if key in ('rssi', 'rsrp') else "дБ" if key == 'sinr' else "дБ"
                tooltip += f"{key.upper()}: {val:.1f} {unit}\n"
            else:
                tooltip += f"{key.upper()}: --\n"
        self.tray_icon.setToolTip(tooltip.strip())

    def tray_icon_activated(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            self.toggle_window()

    def toggle_window(self):
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()
            self.activateWindow()

    def quit_app(self):
        self.tray_icon.hide()
        self.cleanup()
        QApplication.quit()

    def closeEvent(self, event):
        event.ignore()
        self.hide()

    def cleanup(self):
        if hasattr(self, '_cleaned_up') and self._cleaned_up:
            return
        self._cleaned_up = True

        self.save_to_db()
        self.flush_today_buffer()

        if hasattr(self, 'worker') and self.worker:
            self.worker.stop()
        if hasattr(self, 'worker_thread') and self.worker_thread:
            self.worker_thread.quit()
            self.worker_thread.wait()

        for timer in [self.save_timer, self.day_check_timer,
                      self.buffer_save_timer, self.reconnect_timer, self.status_timer]:
            if timer:
                timer.stop()
        for timer in self.zoom_timers.values():
            if timer:
                timer.stop()

        if hasattr(self, 'db') and self.db:
            self.db.close()

        if hasattr(self, 'gen_process') and self.gen_process:
            if self.gen_process.state() != QProcess.NotRunning:
                self.gen_process.terminate()
                self.gen_process.waitForFinished(1000)

    # ---------- Методы вычисления качества ----------
    def get_latest_values(self):
        latest = {}
        for p in self.params:
            if self.data[p]:
                latest[p] = self.data[p][-1][1]
        return latest

    def compute_quality_percent(self, signal_dict):
        def normalize(value, min_val, max_val):
            if value is None:
                return None
            try:
                v = float(value)
            except (ValueError, TypeError):
                return None
            v = max(min_val, min(max_val, v))
            return (v - min_val) / (max_val - min_val)

        rsrp = normalize(signal_dict.get('rsrp'), -120, -50)
        sinr = normalize(signal_dict.get('sinr'), -5, 30)
        rsrq = normalize(signal_dict.get('rsrq'), -20, -5)
        rssi = normalize(signal_dict.get('rssi'), -100, -50)

        weighted_sum = 0.0
        total_weight = 0.0

        if rsrp is not None:
            weighted_sum += rsrp * WEIGHT_RSRP
            total_weight += WEIGHT_RSRP
        if sinr is not None:
            weighted_sum += sinr * WEIGHT_SINR
            total_weight += WEIGHT_SINR
        if rsrq is not None:
            weighted_sum += rsrq * WEIGHT_RSRQ
            total_weight += WEIGHT_RSRQ
        if rssi is not None:
            weighted_sum += rssi * WEIGHT_RSSI
            total_weight += WEIGHT_RSSI

        if total_weight == 0:
            return None

        quality = weighted_sum / total_weight
        return int(round(quality * 100))

    def update_percent_display(self, signal_data=None):
        if signal_data is None:
            signal_data = self.last_values
        else:
            numeric_data = {}
            for key, val in signal_data.items():
                if key in self.params:
                    numeric_data[key] = self.parse_value(val)
            signal_data = numeric_data

        percent = self.compute_quality_percent(signal_data)
        if percent is None:
            self.percent_label.setText("--%")
            self.signal_bars.set_bars_from_percent(None)
        else:
            self.percent_label.setText(f"{percent}%")
            self.signal_bars.set_bars_from_percent(percent)

        bars = self.signal_bars.bars
        self.update_tray_icon(bars, signal_data, percent)

    # Обновление информации об операторе и статусе подключения
    def update_network_info(self):
        """Запросить и обновить название оператора и статус подключения."""
        # Оператор
        plmn_str = self.api.get_plmn()
        operator_name = None
        if plmn_str:
            # Пробуем парсить как XML
            if plmn_str.lstrip().startswith('<'):
                try:
                    root = ET.fromstring(plmn_str)
                    # Ищем возможные теги с названием оператора
                    for tag in ['plmn_name', 'operator', 'fullname', 'name']:
                        elem = root.find(tag)
                        if elem is not None and elem.text:
                            operator_name = elem.text.strip()
                            break
                    # Если не нашли, ищем любой тег, содержащий 'name'
                    if not operator_name:
                        for elem in root.iter():
                            if 'name' in elem.tag.lower() and elem.text:
                                operator_name = elem.text.strip()
                                break
                except ET.ParseError:
                    pass
            # Если не XML, пытаемся разобрать как строку с пробелами
            if not operator_name:
                parts = plmn_str.split()
                # Ищем часть, которая содержит буквы и не состоит только из цифр
                for part in parts:
                    if part.isalpha() and len(part) > 1:
                        operator_name = part
                        break
                # Если не нашли, берём второй элемент (как раньше), если он похож на название
                if not operator_name and len(parts) >= 2:
                    # Проверяем, что второй элемент не является числом
                    if not parts[1].replace('-', '').replace('.', '').isdigit():
                        operator_name = parts[1]
                    elif len(parts) >= 3:
                        operator_name = parts[2]
        if operator_name:
            self.current_operator = operator_name
            self.operator_label.setText(operator_name if operator_name else "--")
        else:
            self.current_operator = "--"
            self.operator_label.setText("--")

        # Статус подключения - показываем только слово (Подключено/Отключено/--)
        status_raw = self.api.get_mobile_dataswitch()
        if status_raw == "1":
            self.current_connection_status = "Подключено"
            self.connection_label.setText("Подключено")
        elif status_raw == "0":
            self.current_connection_status = "Отключено"
            self.connection_label.setText("Отключено")
        else:
            self.current_connection_status = "--"
            self.connection_label.setText("--")

    # ---------- Синхронизация (исправленная) ----------
    def toggle_sync(self):
        self.sync_enabled = not self.sync_enabled
        if self.sync_enabled:
            self.sync_button.setText("🔒 Sync")
            self.sync_button.setToolTip("Синхронизация включена")
            for p in self.params:
                self.manual_zoom[p] = True
                self.views[p].manual_zoom = True
                self.zoom_timers[p].stop()
            self.sync_all_x_ranges()
            for p in self.params:
                self.adjust_y_only(p)
        else:
            self.sync_button.setText("🔓 Sync")
            self.sync_button.setToolTip("Синхронизация выключена")
            for p in self.params:
                self.manual_zoom[p] = False
                self.views[p].manual_zoom = False
            for p in self.params:
                self.auto_fit_axes(p)
        self.update_sync_button_style()

    def update_sync_button_style(self):
        if self.sync_enabled:
            self.sync_button.setStyleSheet("background-color: #2a7a2a; color: white;")
        else:
            self.sync_button.setStyleSheet("")

    def sync_all_x_ranges(self, source_param=None):
        if not self.sync_enabled:
            return
        if source_param is None:
            source_param = self.params[0]
        if source_param not in self.axis_x:
            return
        ax_source = self.axis_x[source_param]
        min_ms = ax_source.min().toMSecsSinceEpoch()
        max_ms = ax_source.max().toMSecsSinceEpoch()
        if min_ms >= max_ms:
            return

        for param in self.params:
            if param == source_param:
                continue
            ax = self.axis_x[param]
            ax.blockSignals(True)
            ax.setRange(QDateTime.fromMSecsSinceEpoch(min_ms),
                        QDateTime.fromMSecsSinceEpoch(max_ms))
            ax.blockSignals(False)
            self.adjust_y_only(param)

    def on_x_range_changed(self, param, min_ms, max_ms):
        if self.sync_enabled:
            self.sync_all_x_ranges(param)
        self.adjust_y_only(param)

    def on_zoom_changed(self, param, manual):
        self.manual_zoom[param] = manual
        if not manual:
            if self.sync_enabled:
                self.sync_all_x_ranges(param)
                for p in self.params:
                    self.adjust_y_only(p)
            else:
                self.auto_fit_axes(param)

    def adjust_y_only(self, param):
        data_points = self.data[param]
        if not data_points:
            return

        ax_x = self.axis_x[param]
        min_x = ax_x.min().toMSecsSinceEpoch()
        max_x = ax_x.max().toMSecsSinceEpoch()

        visible_vals = [val for ts, val in data_points if min_x <= ts <= max_x]
        if not visible_vals:
            return

        min_val = min(visible_vals)
        max_val = max(visible_vals)
        margin = max(abs(max_val - min_val) * 0.05, 1.0)

        ax_y = self.axis_y[param]
        ax_y.setRange(min_val - margin, max_val + margin)
        self.update_stats_for_param(param)

    def auto_fit_axes(self, param):
        data_points = self.data[param]
        if not data_points:
            return

        now = QDateTime.currentDateTime().toMSecsSinceEpoch()
        view_start = now - DEFAULT_VIEW_MINUTES * 60 * 1000
        first_idx = 0
        for i, (ts, _) in enumerate(data_points):
            if ts >= view_start:
                first_idx = i
                break
        else:
            first_idx = 0

        visible_points = data_points[first_idx:]
        if not visible_points:
            visible_points = data_points

        min_time = min(ts for ts, _ in visible_points)
        max_time = max(ts for ts, _ in visible_points)
        min_val = min(val for _, val in visible_points)
        max_val = max(val for _, val in visible_points)

        margin_y = max(abs(max_val - min_val) * 0.05, 1.0)
        margin_x = max((max_time - min_time) * 0.05, 1000)

        ax_x = self.axis_x[param]
        ax_y = self.axis_y[param]
        ax_x.blockSignals(True)
        ax_x.setRange(QDateTime.fromMSecsSinceEpoch(int(min_time - margin_x)),
                      QDateTime.fromMSecsSinceEpoch(int(max_time + margin_x)))
        ax_x.blockSignals(False)
        ax_y.setRange(min_val - margin_y, max_val + margin_y)

        self.update_stats_for_param(param)

    # ---------- Загрузка данных ----------
    def load_day_data(self, date_str):
        if not date_str:
            return
        self.current_date_str = date_str
        self.clear_all_data()

        now = QDateTime.currentDateTime()
        if date_str == now.toString("yyyy-MM-dd"):
            end_ms = now.toMSecsSinceEpoch()
            start_ms = QDateTime(now.date(), QTime(0, 0, 0)).toMSecsSinceEpoch()
        else:
            start_ms = None
            end_ms = None

        for param in self.params:
            rows = self.db.load_day_range(date_str, param, start_ms, end_ms)
            self.data[param] = rows
            if rows:
                self.last_values[param] = rows[-1][1]
            else:
                self.last_values[param] = None

        self.rebuild_all_series()
        for param in self.params:
            chart = self.charts[param]
            for series in self.series_lists[param]:
                chart.addSeries(series)
                series.attachAxis(self.axis_x[param])
                series.attachAxis(self.axis_y[param])
            if not self.sync_enabled:
                self.auto_fit_axes(param)
            else:
                self.adjust_y_only(param)
            chart.update()
            self.update_stats_for_param(param)
            if self.last_values[param] is not None:
                self.update_chart_title(param, self.last_values[param])
            else:
                self.update_chart_title(param, None)

        if self.sync_enabled:
            self.sync_all_x_ranges()
            for p in self.params:
                self.adjust_y_only(p)

        latest_signal = {}
        for p in self.params:
            if self.data[p]:
                latest_signal[p] = self.data[p][-1][1]

        self.update_percent_display(latest_signal if latest_signal else None)

    def flush_today_buffer(self):
        today = QDateTime.currentDateTime().toString("yyyy-MM-dd")
        batch_data = {}
        for param in self.params:
            if self.buffer_today_data[param]:
                batch_data[param] = self.buffer_today_data[param]
                self.buffer_today_data[param] = []
        if batch_data:
            self.db.save_batch(today, batch_data)

    def update_date_list(self):
        dates = self.db.get_available_dates()
        current = self.date_combo.currentText()
        self.date_combo.clear()
        for d in dates:
            self.date_combo.addItem(d)
        today = QDateTime.currentDateTime().toString("yyyy-MM-dd")
        if self.date_combo.findText(today) == -1:
            self.date_combo.addItem(today)
        if current and self.date_combo.findText(current) != -1:
            self.date_combo.setCurrentText(current)
        elif today:
            self.date_combo.setCurrentText(today)

    def check_day_change(self):
        today = QDateTime.currentDateTime().toString("yyyy-MM-dd")
        if self.current_date_str != today:
            self.save_to_db()
            self.current_date_str = today
            self.clear_all_data()
            self.load_day_data(today)
            self.update_date_list()
            idx = self.date_combo.findText(today)
            if idx >= 0:
                self.date_combo.setCurrentIndex(idx)

    def clear_all_data(self):
        for param in self.params:
            self.data[param].clear()
            for series in self.series_lists[param]:
                self.charts[param].removeSeries(series)
            self.series_lists[param].clear()

    def update_chart_title(self, param, value):
        chart = self.charts[param]
        base_name = self.display_names[param]
        if value is not None:
            color = self.get_color_for_category(self.get_color_category(param, value))
            color_hex = color.name()
            title = f"{base_name}: <span style='color:{color_hex}'>{value:.2f}</span>"
        else:
            title = base_name
        chart.setTitle(title)

    def go_to_today(self):
        self.save_to_db()
        self.flush_today_buffer()
        today = QDateTime.currentDateTime().toString("yyyy-MM-dd")
        if self.date_combo.findText(today) == -1:
            self.date_combo.addItem(today)
        self.date_combo.setCurrentText(today)
        self.load_day_data(today)

    def on_date_changed(self, date_str):
        if date_str and date_str != self.current_date_str:
            self.save_to_db()
            self.load_day_data(date_str)

    def restore_auto_zoom(self, param):
        if self.sync_enabled:
            self.adjust_y_only(param)
            return
        self.manual_zoom[param] = False
        self.views[param].manual_zoom = False
        self.auto_fit_axes(param)

    def on_user_interacted(self, param):
        if not self.sync_enabled:
            self.zoom_timers[param].start(AUTO_ZOOM_TIMEOUT * 1000)

    def update_stats_for_param(self, param):
        data_points = self.data[param]
        if not data_points:
            self.stats_labels[param].setText("Ср: -- | Мин: -- | Макс: -- | Мед: --")
            return

        ax = self.axis_x[param]
        min_ms = ax.min().toMSecsSinceEpoch()
        max_ms = ax.max().toMSecsSinceEpoch()

        visible_vals = [val for ts, val in data_points if min_ms <= ts <= max_ms]
        if not visible_vals:
            self.stats_labels[param].setText("Ср: -- | Мин: -- | Макс: -- | Мед: --")
            return

        avg = mean(visible_vals)
        min_val = min(visible_vals)
        max_val = max(visible_vals)
        med = median(visible_vals)

        def colorize(value):
            cat = self.get_color_category(param, value)
            if cat is None:
                return f"{value:.2f}"
            color = self.get_color_for_category(cat)
            return f"<span style='color:{color.name()}'>{value:.2f}</span>"

        text = f"Ср: {colorize(avg)} | Мин: {colorize(min_val)} | Макс: {colorize(max_val)} | Мед: {colorize(med)}"
        self.stats_labels[param].setText(text)

    def get_nearest_point(self, param, time_ms):
        data_points = self.data[param]
        if not data_points:
            return None

        low, high = 0, len(data_points) - 1
        best_idx = 0
        best_dist = float('inf')
        while low <= high:
            mid = (low + high) // 2
            t_ms, val = data_points[mid]
            dist = abs(t_ms - time_ms)
            if dist < best_dist:
                best_dist = dist
                best_idx = mid
            if t_ms < time_ms:
                low = mid + 1
            else:
                high = mid - 1

        for i in [best_idx - 1, best_idx + 1]:
            if 0 <= i < len(data_points):
                t_ms, val = data_points[i]
                if abs(t_ms - time_ms) < best_dist:
                    best_dist = abs(t_ms - time_ms)
                    best_idx = i

        t_ms, val = data_points[best_idx]
        if abs(t_ms - time_ms) > TOOLTIP_MAX_AGE_MS:
            return None
        return data_points[best_idx]

    def get_color_category(self, param, value):
        if value is None:
            return None
        try:
            numeric = float(value)
        except:
            return None

        if param == "rsrp":
            if numeric >= -80:
                return "green"
            elif numeric >= -100:
                return "orange"
            else:
                return "red"
        elif param == "rsrq":
            if numeric >= -10:
                return "green"
            elif numeric >= -15:
                return "orange"
            else:
                return "red"
        elif param == "sinr":
            if numeric >= 20:
                return "green"
            elif numeric >= 10:
                return "yellow"
            elif numeric >= 0:
                return "orange"
            else:
                return "red"
        elif param == "rssi":
            if numeric >= -65:
                return "green"
            elif numeric >= -85:
                return "orange"
            else:
                return "red"
        return None

    def get_color_for_category(self, category):
        if category == "green":
            return QColor("green")
        elif category == "orange":
            return QColor("orange")
        elif category == "red":
            return QColor("red")
        elif category == "yellow":
            return QColor("yellow")
        return QColor("white")

    def rebuild_all_series(self):
        for param in self.params:
            chart = self.charts.get(param)
            if chart:
                for series in self.series_lists[param]:
                    chart.removeSeries(series)
            self.series_lists[param].clear()

            if not self.data[param]:
                series = QLineSeries()
                series.setName(param)
                pen = QPen()
                pen.setWidth(2)
                series.setPen(pen)
                self.series_lists[param].append(series)
                continue

            points = self.data[param]
            segments = []
            current_segment = [points[0]]
            current_color = self.get_color_category(param, points[0][1])

            for i in range(1, len(points)):
                prev_ts, prev_val = points[i - 1]
                curr_ts, curr_val = points[i]
                diff = curr_ts - prev_ts
                curr_color = self.get_color_category(param, curr_val)

                if diff > GAP_THRESHOLD * 1000:
                    segments.append((current_segment, current_color))
                    current_segment = [points[i]]
                    current_color = curr_color
                elif curr_color != current_color:
                    segments.append((current_segment, current_color))
                    current_segment = [points[i - 1], points[i]]
                    current_color = curr_color
                else:
                    current_segment.append(points[i])

            if current_segment:
                segments.append((current_segment, current_color))

            for seg, color_cat in segments:
                series = QLineSeries()
                series.setName(param)
                pen = QPen()
                pen.setWidth(2)
                pen.setColor(self.get_color_for_category(color_cat))
                series.setPen(pen)
                for ts_ms, val in seg:
                    series.append(ts_ms, val)
                self.series_lists[param].append(series)

            if not self.series_lists[param]:
                series = QLineSeries()
                series.setName(param)
                pen = QPen()
                pen.setWidth(2)
                series.setPen(pen)
                self.series_lists[param].append(series)

    def save_to_db(self):
        now = QDateTime.currentDateTime()
        today = now.toString("yyyy-MM-dd")
        cutoff = now.addDays(-1)
        cutoff_ms = cutoff.toMSecsSinceEpoch()
        self.db.delete_older_than(today, cutoff_ms)

        batch_data = {}
        for param in self.params:
            if self.pending_db_data[param]:
                batch_data[param] = self.pending_db_data[param]
                self.pending_db_data[param] = []

        if batch_data:
            self.db.save_batch(today, batch_data)

    def parse_value(self, value_str):
        if value_str is None:
            return None
        match = re.search(r'[-+]?\d*\.?\d+', str(value_str))
        if match:
            return float(match.group())
        return None

    def update_data(self, data, ping_ms):
        self.consecutive_failures = 0
        self.reconnect_timer.stop()

        self.ping_label.setText(f"Пинг: {ping_ms:.0f} мс")

        now = QDateTime.currentDateTime()
        now_ms = now.toMSecsSinceEpoch()
        today = now.toString("yyyy-MM-dd")

        if self.current_date_str != today:
            for param in self.params:
                if param in data:
                    value_str = data[param]
                    value = self.parse_value(value_str)
                    if value is not None:
                        self.buffer_today_data[param].append((now_ms, value))
            return

        for param in self.params:
            if param not in data:
                continue
            value_str = data[param]
            value = self.parse_value(value_str)
            if value is None:
                continue

            prev_point = None
            if self.data[param]:
                prev_point = self.data[param][-1]

            gap = False
            if self.data[param]:
                last_ts, _ = self.data[param][-1]
                diff = now_ms - last_ts
                if diff > GAP_THRESHOLD * 1000:
                    gap = True

            self.last_values[param] = value
            self.data[param].append((now_ms, value))
            self.pending_db_data[param].append((now_ms, value))

            cutoff = now.addDays(-1).toMSecsSinceEpoch()
            removed = False
            while self.data[param] and self.data[param][0][0] < cutoff:
                self.data[param].pop(0)
                removed = True

            if removed:
                self.rebuild_all_series()
                chart = self.charts[param]
                for series in self.series_lists[param]:
                    chart.addSeries(series)
                    series.attachAxis(self.axis_x[param])
                    series.attachAxis(self.axis_y[param])
                if not self.sync_enabled:
                    self.auto_fit_axes(param)
                else:
                    self.adjust_y_only(param)
                chart.update()
                self.update_stats_for_param(param)
                self.update_chart_title(param, value)
                continue

            new_color_cat = self.get_color_category(param, value)
            if self.series_lists[param]:
                last_series = self.series_lists[param][-1]
                pen = last_series.pen()
                current_color = pen.color()
                new_color = self.get_color_for_category(new_color_cat)

                if gap or current_color != new_color:
                    chart = self.charts[param]
                    new_series = QLineSeries()
                    new_series.setName(param)
                    pen_new = QPen()
                    pen_new.setWidth(2)
                    pen_new.setColor(new_color)
                    new_series.setPen(pen_new)
                    if not gap and prev_point is not None:
                        new_series.append(prev_point[0], prev_point[1])
                    new_series.append(now_ms, value)
                    chart.addSeries(new_series)
                    new_series.attachAxis(self.axis_x[param])
                    new_series.attachAxis(self.axis_y[param])
                    self.series_lists[param].append(new_series)
                else:
                    last_series.append(now_ms, value)
            else:
                chart = self.charts[param]
                new_series = QLineSeries()
                new_series.setName(param)
                pen_new = QPen()
                pen_new.setWidth(2)
                pen_new.setColor(self.get_color_for_category(new_color_cat))
                new_series.setPen(pen_new)
                new_series.append(now_ms, value)
                chart.addSeries(new_series)
                new_series.attachAxis(self.axis_x[param])
                new_series.attachAxis(self.axis_y[param])
                self.series_lists[param].append(new_series)

            if not self.sync_enabled and not self.manual_zoom[param]:
                self.auto_fit_axes(param)
            else:
                self.adjust_y_only(param)

            self.charts[param].update()
            self.update_stats_for_param(param)
            self.update_chart_title(param, value)

        self.update_percent_display(self.last_values)

        # Если включена синхронизация статуса с основным опросом
        if self.config["STATUS_UPDATE_SYNC"]:
            self.update_network_info()

    def show_error(self, message):
        self.consecutive_failures += 1
        if self.consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
            if not self.reconnect_timer.isActive():
                self.api.reauthenticate()
                self.reconnect_timer.start(RECONNECT_INTERVAL * 1000)

    def try_reconnect(self):
        self.api.reauthenticate()
        # Обновить информацию после переподключения
        self.update_network_info()

    # ---------- Описания для графиков ----------
    def show_param_description(self, param):
        if param in self.descriptions:
            self.info_label.setText(self.descriptions[param])
        else:
            self.info_label.setText("Описание недоступно")

    def clear_param_description(self):
        self.info_label.setText("Наведите курсор на график для получения справки")

    # ---------- Генерация изображений ----------
    def generate_plots(self):
        if self.gen_process is not None:
            try:
                if self.gen_process.state() != QProcess.NotRunning:
                    self.gen_info_label.setText("Генерация уже выполняется...")
                    return
            except:
                pass
            self.gen_process = None

        dates = self.db.get_available_dates()
        if not dates:
            self.gen_info_label.setText("Нет данных для генерации.")
            return

        self.btn_gen.setEnabled(False)
        self.gen_info_label.setText("Генерация изображений... (это может занять время)")
        self.gen_output_buffer = ""

        self.gen_process = QProcess()
        self.gen_process.setProgram(sys.executable)
        self.gen_process.setArguments([__file__, "--generate"])

        self.gen_process.finished.connect(self.on_generation_finished)
        self.gen_process.errorOccurred.connect(self.on_generation_error)
        self.gen_process.readyReadStandardOutput.connect(self.on_generation_output)

        self.gen_process.start()

    def on_generation_output(self):
        if self.gen_process is None:
            return
        data = self.gen_process.readAllStandardOutput().data().decode('utf-8', errors='ignore')
        self.gen_output_buffer += data

    def on_generation_finished(self, exit_code, exit_status):
        self.btn_gen.setEnabled(True)
        if exit_status == QProcess.NormalExit and exit_code == 0:
            created = 0
            skipped = 0
            for line in self.gen_output_buffer.splitlines():
                if line.startswith("CREATED="):
                    created = int(line.split("=")[1])
                elif line.startswith("SKIPPED="):
                    skipped = int(line.split("=")[1])
            if created == 0:
                self.gen_info_label.setText(f"Ни одного нового изображения не создано (пропущено {skipped}).")
            else:
                self.gen_info_label.setText(
                    f"Генерация завершена: создано {created}, пропущено {skipped} (существующие или текущий день).")
        else:
            self.gen_info_label.setText("Ошибка при генерации изображений.")
            err = self.gen_process.readAllStandardError().data().decode('utf-8', errors='ignore')
            if err:
                self.gen_info_label.setText(f"Ошибка генерации: {err[:100]}...")

        self.gen_process.deleteLater()
        self.gen_process = None
        self.gen_output_buffer = ""

    def on_generation_error(self, error):
        self.btn_gen.setEnabled(True)
        self.gen_info_label.setText(f"Ошибка запуска генерации: {error}")
        if self.gen_process:
            self.gen_process.deleteLater()
            self.gen_process = None
            self.gen_output_buffer = ""

    def open_plots_folder(self):
        """Открывает папку с изображениями в проводнике"""
        if os.path.exists(PLOTS_FOLDER):
            QDesktopServices.openUrl(QUrl.fromLocalFile(PLOTS_FOLDER))
        else:
            QMessageBox.warning(self, "Папка не найдена", f"Папка {PLOTS_FOLDER} не существует.")


def set_dark_theme(app):
    """Устанавливает тёмную тему для всего приложения"""
    app.setStyle("Fusion")
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(53, 53, 53))
    palette.setColor(QPalette.WindowText, Qt.white)
    palette.setColor(QPalette.Base, QColor(25, 25, 25))
    palette.setColor(QPalette.AlternateBase, QColor(53, 53, 53))
    palette.setColor(QPalette.ToolTipBase, Qt.black)
    palette.setColor(QPalette.ToolTipText, Qt.white)
    palette.setColor(QPalette.Text, Qt.white)
    palette.setColor(QPalette.Button, QColor(53, 53, 53))
    palette.setColor(QPalette.ButtonText, Qt.white)
    palette.setColor(QPalette.BrightText, Qt.red)
    palette.setColor(QPalette.Link, QColor(42, 130, 218))
    palette.setColor(QPalette.Highlight, QColor(42, 130, 218))
    palette.setColor(QPalette.HighlightedText, Qt.black)
    app.setPalette(palette)


# ============================================================
#  ТОЧКА ВХОДА
# ============================================================
if __name__ == "__main__":
    if "--generate" in sys.argv:
        run_generation(DB_FOLDER, PLOTS_FOLDER, DPI)
        sys.exit(0)

    app = QApplication(sys.argv)
    set_dark_theme(app)

    config = ConfigManager.load()
    api = ModemAPI(config["BASE_URL"], login=config["LOGIN"], password=config["PASSWORD"])
    db = Database(DB_FOLDER)
    window = MainWindow(api, db)

    icon_path = get_resource_path("icon.ico")
    if os.path.exists(icon_path):
        window.setWindowIcon(QIcon(icon_path))
    else:
        print("Предупреждение: иконка не найдена по пути", icon_path)

    window.show()
    sys.exit(app.exec())
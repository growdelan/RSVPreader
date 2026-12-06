"""A local EPUB speed reader. Run with python app.py."""
import html
import json
import os
import sys
import tempfile
from pathlib import Path

from bs4 import BeautifulSoup
from ebooklib import ITEM_DOCUMENT, ITEM_IMAGE, epub
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QKeySequence, QPixmap
from PyQt5.QtWidgets import (
    QApplication, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QMainWindow, QMessageBox, QProgressBar, QPushButton, QShortcut,
    QSlider, QTextBrowser, QVBoxLayout, QWidget,
)

# Preserve the previous release's file locations and JSON formats.
PROGRESS_JSON = Path("reading_progress.json")
SETTINGS_JSON = Path("app_settings.json")
ACCENT = "#ffb482"

STYLE = """
QMainWindow, QDialog { background: #101418; }
QWidget { color: #edf0f2; font-size: 13px; }
QLabel { background: transparent; }
QFrame#stage { background: #171d23; border: 1px solid #303a45; border-radius: 18px; }
QFrame#controls { background: #171d23; border: 1px solid #303a45; border-radius: 14px; }
QLabel#logo { color: #ffb482; font-size: 24px; font-weight: bold; }
QLabel#brand { font-size: 19px; font-weight: bold; }
QLabel#eyebrow { color: #b8c2cd; font-size: 11px; font-weight: bold; }
QLabel#muted { color: #b8c2cd; }
QLabel#book { font-size: 17px; font-weight: bold; }
QLabel#value { color: #ffb482; font-weight: bold; }
QLabel#cover { background: #222c35; border: 1px solid #394653; border-radius: 6px; color: #b8c2cd; }
QPushButton { background: #25313c; border: 1px solid #435160; border-radius: 8px; padding: 8px 14px; font-weight: bold; }
QPushButton:hover { background: #303e4b; }
QPushButton:pressed { background: #1c252d; }
QPushButton:focus { border: 1px solid #ffb482; }
QPushButton:disabled { background: #1e262e; border-color: #303a45; color: #84919e; }
QPushButton#primary { background: #ffb482; color: #211a17; border-color: #ffb482; }
QPushButton#primary:hover { background: #ffc6a1; }
QPushButton#primary:pressed { background: #eb9868; }
QPushButton#primary:focus { border-color: #ffffff; }
QPushButton#primary:disabled { background: #32383e; color: #a7afb7; border-color: #434d57; }
QSlider::groove:horizontal { height: 4px; background: #3a4651; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #ffb482; border-radius: 2px; }
QSlider::handle:horizontal { background: #edf0f2; border: 1px solid #171d23; width: 14px; margin: -5px 0; border-radius: 7px; }
QSlider:focus::handle { border-color: #ffb482; }
QProgressBar { background: #35404b; border: 0; border-radius: 3px; }
QProgressBar::chunk { background: #ffb482; border-radius: 3px; }
QTextBrowser { background: #171d23; border: 1px solid #435160; border-radius: 8px; padding: 12px; font-size: 16px; }
"""


def read_json(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write_json(path, data):
    # Atomic replacement protects the old save if the app stops mid-write.
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False,
    ) as stream:
        temp = Path(stream.name)
        try:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.close()
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def bounded(value, default, low, high):
    return min(high, max(low, value)) if type(value) is int else default


def read_book(path):
    book = epub.read_epub(path)
    # Keep extraction and word indices compatible with the original reader.
    words = " ".join(
        BeautifulSoup(item.get_content(), "html.parser").get_text()
        for item in book.get_items()
        if item.get_type() == ITEM_DOCUMENT
    ).split()
    if not words:
        raise ValueError("Ten EPUB nie zawiera tekstu do czytania.")
    title = book.get_metadata("DC", "title")
    cover = next((
        item.get_content()
        for item in book.get_items()
        if item.get_type() == ITEM_IMAGE and "cover" in item.get_name().lower()
    ), None)
    return (title[0][0] if title and title[0][0] else Path(path).stem), words, cover


def label(text="", name="", align=Qt.AlignLeft):
    widget = QLabel(text)
    widget.setTextFormat(Qt.PlainText)
    widget.setObjectName(name)
    widget.setAlignment(align | Qt.AlignVCenter)
    return widget


def button(text, callback, primary=False):
    widget = QPushButton(text)
    if primary:
        widget.setObjectName("primary")
    widget.clicked.connect(callback)
    return widget


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("RSVPreader")
        self.setMinimumSize(600, 540)
        self.resize(880, 660)
        self.setStyleSheet(STYLE)
        self.settings = read_json(SETTINGS_JSON)
        self.wpm = bounded(self.settings.get("words_per_minute"), 300, 100, 600)
        # Keep an explicit legacy setting; give new installs a larger word.
        self.word_size = bounded(self.settings.get("font_size"), 42, 10, 72)
        self.words = []
        self.path = None
        self.index = 0  # Next unread word, same meaning as in the old JSON.
        self.saved_index = 0
        self.running = False
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.advance)
        self.build_ui()
        self.refresh()

    def build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(26, 22, 26, 18)
        layout.setSpacing(14)

        header = QHBoxLayout()
        header.setSpacing(10)
        header.addWidget(label("◈", "logo"))
        header.addWidget(label("RSVPreader", "brand"))
        header.addStretch()
        self.open_button = button("Otwórz EPUB…", self.choose_file, True)
        header.addWidget(self.open_button)
        layout.addLayout(header)

        stage = QFrame(objectName="stage")
        stage_layout = QVBoxLayout(stage)
        stage_layout.setContentsMargins(22, 18, 22, 16)
        stage_layout.setSpacing(10)

        book_row = QHBoxLayout()
        book_row.setSpacing(12)
        self.cover = label("EPUB", "cover", Qt.AlignHCenter)
        self.cover.setFixedSize(38, 48)
        book_row.addWidget(self.cover)
        book_labels = QVBoxLayout()
        book_labels.setSpacing(3)
        self.book_title = label("Twoja książka", "book")
        self.book_title.setWordWrap(True)
        self.book_title.setMaximumHeight(48)
        book_labels.addWidget(self.book_title)
        book_labels.addWidget(label("CZYTNIK JEDNEGO SŁOWA", "eyebrow"))
        book_row.addLayout(book_labels, 1)
        self.state = label("BRAK KSIĄŻKI", "value", Qt.AlignRight)
        book_row.addWidget(self.state)
        stage_layout.addLayout(book_row)

        stage_layout.addStretch(1)
        self.word = label("Czytaj w swoim tempie.", align=Qt.AlignHCenter)
        self.word.setTextFormat(Qt.RichText)
        self.word.setWordWrap(True)
        self.word.setMinimumHeight(90)
        stage_layout.addWidget(self.word)
        self.hint = label("Otwórz własny plik EPUB, żeby zacząć.", "muted", Qt.AlignHCenter)
        self.hint.setWordWrap(True)
        stage_layout.addWidget(self.hint)
        stage_layout.addStretch(1)

        progress_row = QHBoxLayout()
        progress_row.addWidget(label("POSTĘP", "eyebrow"))
        progress_row.addStretch()
        self.progress_number = label("0%", "value")
        progress_row.addWidget(self.progress_number)
        stage_layout.addLayout(progress_row)
        self.progress = QProgressBar()
        self.progress.setAccessibleName("Postęp czytania")
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        stage_layout.addWidget(self.progress)
        layout.addWidget(stage, 1)

        control = QFrame(objectName="controls")
        controls = QVBoxLayout(control)
        controls.setSpacing(11)
        controls.setContentsMargins(16, 13, 16, 13)
        settings_row = QHBoxLayout()
        settings_row.setSpacing(20)
        settings_row.addLayout(self.setting("Tempo", " słów/min", 100, 600, self.wpm, self.change_speed))
        settings_row.addLayout(self.setting("Wielkość tekstu", " px", 10, 72, self.word_size, self.change_font))
        controls.addLayout(settings_row)
        actions = QHBoxLayout()
        self.context_button = button("Kontekst", self.show_context)
        self.reset_button = button("Od początku…", self.reset_progress)
        self.play_button = button("Czytaj", self.toggle, True)
        actions.addWidget(self.context_button)
        actions.addWidget(self.reset_button)
        actions.addStretch()
        actions.addWidget(self.play_button)
        controls.addLayout(actions)
        layout.addWidget(control)

        self.footer = label("TYLKO LOKALNIE  /  EPUB BEZ PRZESYŁANIA PLIKÓW", "eyebrow")
        self.footer.setWordWrap(True)
        layout.addWidget(self.footer)
        QShortcut(QKeySequence(QKeySequence.Open), self, activated=self.choose_file)
        QShortcut(QKeySequence(Qt.Key_Space), self, activated=self.toggle)
        self.open_button.setFocus()

    def setting(self, name, suffix, low, high, value, callback):
        layout = QVBoxLayout()
        row = QHBoxLayout()
        row.addWidget(label(name))
        row.addStretch()
        reading = label(f"{value}{suffix}", "value")
        row.addWidget(reading)
        layout.addLayout(row)
        slider = QSlider(Qt.Horizontal)
        slider.setAccessibleName(name)
        slider.setRange(low, high)
        slider.setValue(value)
        slider.valueChanged.connect(lambda n: (reading.setText(f"{n}{suffix}"), callback(n)))
        layout.addWidget(slider)
        return layout

    def choose_file(self):
        if self.running:
            self.pause()
        path, _ = QFileDialog.getOpenFileName(self, "Otwórz książkę", "", "Książka EPUB (*.epub)")
        if path:
            self.open_book(path)

    def open_book(self, path):
        try:
            title, words, cover = read_book(path)
        except Exception as error:
            QMessageBox.warning(self, "Nie udało się otworzyć EPUB",
                                "Sprawdź, czy plik jest poprawnym EPUB-em bez DRM.\n\n"
                                + str(error)[:300])
            return False
        if self.running:
            self.pause()
        elif self.path is not None:
            self.persist_progress()
        self.path, self.words = path, words
        self.index = bounded(read_json(PROGRESS_JSON).get(path), 0, 0, len(words))
        self.saved_index = self.index
        self.book_title.setText(title)
        self.book_title.setToolTip(title)
        self.cover.setText("EPUB")
        pixmap = QPixmap()
        if cover and pixmap.loadFromData(cover):
            self.cover.setPixmap(pixmap.scaled(36, 46, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.refresh()
        self.play_button.setFocus()
        return True

    def change_speed(self, value):
        self.wpm = value
        if self.running:
            self.timer.start(self.interval())
        self.save_settings()

    def change_font(self, value):
        self.word_size = value
        self.refresh()
        self.save_settings()

    def save_settings(self):
        self.settings.update(words_per_minute=self.wpm, font_size=self.word_size)
        self.persist(SETTINGS_JSON, self.settings)

    def persist(self, path, data):
        try:
            write_json(path, data)
        except OSError:
            self.footer.setText("NIE UDAŁO SIĘ ZAPISAĆ DANYCH. SPRAWDŹ UPRAWNIENIA FOLDERU.")
            return False
        return True

    def persist_progress(self):
        if self.path is not None and self.index != self.saved_index:
            data = read_json(PROGRESS_JSON)
            data[self.path] = self.index
            if self.persist(PROGRESS_JSON, data):
                self.saved_index = self.index

    def interval(self):
        return round(60_000 / self.wpm)

    def toggle(self):
        if self.running:
            self.pause()
        elif self.index < len(self.words):
            self.running = True
            self.refresh()
            self.timer.start(self.interval())

    def pause(self):
        self.timer.stop()
        self.running = False
        self.persist_progress()
        self.refresh()

    def advance(self):
        if not self.running:
            return
        self.index += 1
        if self.index >= len(self.words):
            self.pause()
        else:
            if self.index - self.saved_index >= 20:
                self.persist_progress()
            self.refresh()

    def refresh(self):
        total = len(self.words)
        complete = bool(total and self.index == total)
        self.context_button.setEnabled(bool(total))
        self.reset_button.setEnabled(bool(total and self.index))
        self.play_button.setEnabled(bool(total and not complete))
        self.play_button.setText("Pauza" if self.running else ("Wznów" if self.index and not complete else "Czytaj"))
        self.state.setText("CZYTASZ" if self.running else "KONIEC" if complete else
                           "GOTOWE" if total else "BRAK KSIĄŻKI")
        self.progress.setValue(int(1000 * self.index / total) if total else 0)
        self.progress_number.setText(f"{int(100 * self.index / total)}%" if total else "0%")
        if not total:
            self.word.setText('<span style="font-size: 29px; font-weight: 600;">Czytaj w swoim tempie.</span>')
            return
        current = self.words[min(self.index, total - 1)]
        mid = len(current) // 2
        if len(current) > 24:
            safe_size = max(10, min(self.word_size, 900 // len(current)))
        else:
            safe_size = self.word_size
        before, pivot, after = map(html.escape, (current[:mid], current[mid], current[mid + 1:]))
        self.word.setText(
            f'<span style="font-size:{safe_size}px; font-weight:600;">'
            f'{before}<span style="color:{ACCENT};">{pivot}</span>{after}</span>'
        )
        self.hint.setText("Książka przeczytana" if complete else
                          ("SPACJA · Pauza" if self.running else "SPACJA · Rozpocznij lub wznów"))

    def show_context(self):
        if not self.words:
            return
        self.pause()
        selected = min(self.index, len(self.words) - 1)
        dialog = QDialog(self)
        dialog.setStyleSheet(STYLE)
        dialog.setWindowTitle("Kontekst czytania")
        dialog.resize(640, 350)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.addWidget(label("Fragment książki", "brand"))
        text = QTextBrowser()
        text.setOpenLinks(False)
        text.setOpenExternalLinks(False)
        tokens = [html.escape(word) for word in self.words[max(0, selected - 60):selected + 61]]
        relative = min(60, selected)
        tokens[relative] = f'<b style="color:{ACCENT}">{tokens[relative]}</b>'
        text.setHtml(" ".join(tokens))
        layout.addWidget(text)
        layout.addWidget(button("Wróć do czytnika", dialog.accept), alignment=Qt.AlignRight)
        dialog.exec_()

    def reset_progress(self):
        if not self.words:
            return
        self.pause()
        choice = QMessageBox.question(
            self, "Zacząć od początku?", "To wyzeruje postęp tylko w tej książce.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if choice == QMessageBox.Yes:
            self.index = 0
            self.persist_progress()
            self.refresh()

    def closeEvent(self, event):
        self.pause()
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("RSVPreader")
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())

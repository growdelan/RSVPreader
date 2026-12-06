"""Run with QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ebooklib import epub
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QMessageBox

from app import MainWindow


class ReaderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        old = Path.cwd()
        self.addCleanup(os.chdir, old)
        os.chdir(self.home.name)
        self.path = str(Path("demo.epub").resolve())
        book = epub.EpubBook()
        book.set_identifier("rsvp-demo")
        book.set_title("Sztuka czytania")
        book.set_language("pl")
        chapter = epub.EpubHtml(title="Próba", file_name="test.xhtml", lang="pl")
        chapter.set_content("<p>Wszystko zaczyna się od jednego słowa. " + "Czytanie " * 25 + "</p>")
        book.add_item(chapter)
        book.add_item(epub.EpubNcx())
        book.add_item(epub.EpubNav())
        book.spine = [chapter]
        epub.write_epub(self.path, book)
        self.window = MainWindow()
        self.addCleanup(self.window.close)
        self.window.show()
        QTest.qWait(20)

    def test_controls_play_pause_and_reopen_legacy_save(self):
        legacy = Path("reading_progress.json")
        legacy.write_text(json.dumps({self.path: 2, "inna.epub": 4}))
        self.assertTrue(self.window.open_book(self.path))
        self.assertEqual(self.window.index, 2)
        self.assertEqual(self.window.book_title.text(), "Sztuka czytania")
        self.window.change_speed(600)
        QTest.keyClick(self.window.play_button, Qt.Key_Space)
        self.assertTrue(self.window.running)
        QTest.qWait(140)
        self.assertGreater(self.window.index, 2)
        QTest.mouseClick(self.window.play_button, Qt.LeftButton)
        self.assertFalse(self.window.running)
        index = self.window.index
        self.assertEqual(json.loads(legacy.read_text()), {self.path: index, "inna.epub": 4})
        self.assertTrue(self.window.open_book(self.path))
        self.assertEqual(self.window.index, index)

    def test_context_end_reset_and_invalid_file(self):
        self.assertTrue(self.window.open_book(self.path))
        with patch("PyQt5.QtWidgets.QDialog.exec_", return_value=0):
            self.window.toggle()
            self.window.show_context()
        self.assertFalse(self.window.running)
        with patch.object(QMessageBox, "warning") as warn:
            self.assertFalse(self.window.open_book("brak.epub"))
            warn.assert_called_once()
        self.assertEqual(self.window.path, self.path)
        self.window.index = len(self.window.words) - 1
        self.window.toggle()
        self.window.advance()
        self.assertEqual(self.window.progress.value(), 1000)
        self.assertFalse(self.window.play_button.isEnabled())
        with patch.object(QMessageBox, "question", return_value=QMessageBox.No):
            self.window.reset_progress()
        self.assertEqual(self.window.progress.value(), 1000)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            self.window.reset_progress()
        self.assertEqual(self.window.index, 0)
        self.assertEqual(json.loads(Path("reading_progress.json").read_text())[self.path], 0)

    def test_minimum_size_and_settings(self):
        self.window.resize(600, 540)
        self.assertTrue(self.window.open_book(self.path))
        self.window.change_font(54)
        self.window.change_speed(420)
        self.app.processEvents()
        self.assertEqual(self.window.width(), 600)
        for control in (self.window.reset_button, self.window.play_button, self.window.footer):
            self.assertLessEqual(control.mapTo(self.window, control.rect().bottomRight()).x(), 599)
            self.assertLessEqual(control.mapTo(self.window, control.rect().bottomRight()).y(), 539)
        reopened = MainWindow()
        self.addCleanup(reopened.close)
        self.assertEqual((reopened.word_size, reopened.wpm), (54, 420))


if __name__ == "__main__":
    unittest.main()

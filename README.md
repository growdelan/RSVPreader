# RSVPreader

Lokalny czytnik EPUB dla osób, które chcą czytać własne książki metodą RSVP: słowa pojawiają się po kolei w jednym miejscu. Ciemny interfejs eksponuje bieżące słowo, a regulacja tempa i rozmiaru tekstu jest dostępna także w trakcie czytania. Aplikacja nie wysyła książek ani postępu do internetu.

<div align="center">
  <img src="img/img1.png" alt="Ciemny interfejs RSVPreader: jedno słowo, pasek postępu oraz suwaki tempa i rozmiaru tekstu" width="640">
</div>

## Uruchomienie

W terminalu przejdź do katalogu projektu. Wymagany jest Python 3 (sprawdzona wersja: 3.12).

### macOS i Linux

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

### Windows (PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Internet jest potrzebny podczas instalacji zależności, nie podczas czytania. Otwórz EPUB bez DRM przez **Otwórz EPUB…** lub skrótem **⌘O** (macOS) albo **Ctrl+O** (Linux i Windows). **Spacja** uruchamia albo zatrzymuje czytanie. **Kontekst** pokazuje otoczenie słowa i zostawia czytnik w pauzie.

## Aktualizacja bez utraty postępu

W istniejącym folderze czytnika zrób kopię dotychczasowego `app.py` i zamień go na nowy. Uruchom aplikację z tego samego katalogu i otwórz książkę z tej samej ścieżki. Czytnik zachowuje zgodność z plikami `reading_progress.json` i `app_settings.json` oraz dotychczasowe zależności.

Jeśli wolisz użyć nowego folderu, przed uruchomieniem skopiuj do niego oba stare pliki JSON, jeśli istnieją. Nie zmieniaj lokalizacji plików EPUB, jeśli chcesz zachować przypisany do nich postęp. Aplikacja zapisuje pozycję podczas czytania, po pauzie oraz przy zamykaniu.

## Testy

```sh
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -v
```

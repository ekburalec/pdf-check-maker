# PDF-чек-мейкер

Консольный генератор PDF-счетов из CSV или JSON. Рассчитывает суммы товаров, оформляет счёт по HTML-шаблону и сохраняет его в `output/`.

## Установка и запуск на Windows

Нужен Python 3.10+. Для генерации PDF установите Pango через [MSYS2](https://www.msys2.org/): в терминале MSYS2 UCRT64 выполните `pacman -S mingw-w64-ucrt-x86_64-pango`. Подробности для Windows и других ОС: [инструкция WeasyPrint](https://doc.courtbouillon.org/weasyprint/stable/first_steps.html).

В PowerShell из папки проекта:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

В меню выберите файл данных, шаблон и номер счёта. Готовый PDF откроется автоматически.

## Запуск без меню

```powershell
.\.venv\Scripts\python.exe main.py --data data/invoices.csv --template templates/invoice.html --invoice-id INV-001 --no-open
```

Данные находятся в `data/`, шаблон в `templates/`, шрифты в `assets/fonts/`. Папка `output/` создаётся при запуске. Для своих счетов используйте структуру приложенных CSV/JSON.

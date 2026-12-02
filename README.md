# PDF-чек-мейкер

Консольный генератор счетов на Python: выберите CSV или JSON, HTML-шаблон и номер счёта. Программа соберёт товары выбранного счёта, рассчитает суммы, сохранит PDF в `output` и откроет его системным просмотрщиком.

![Пример счёта](examples/invoice_INV-001.png)

## Быстрый запуск на Windows

Откройте PowerShell в папке проекта. Требуется Python 3.10 или новее; проверено на Python 3.14 и Windows.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe pdf_generator.py
```

Активация окружения необязательна: команды выше напрямую используют его Python.

### Системные зависимости WeasyPrint

Кроме Python-библиотек, WeasyPrint нужны Pango и связанные нативные библиотеки. Актуальная [официальная инструкция](https://doc.courtbouillon.org/weasyprint/stable/first_steps.html#windows) предлагает MSYS2:

1. Установите [MSYS2](https://www.msys2.org/) с обычным расположением `C:\msys64`.
2. Откройте терминал **MSYS2 UCRT64** и выполните:

```sh
pacman -S mingw-w64-ucrt-x86_64-pango
```

Скрипт автоматически ищет библиотеки в `C:\msys64\ucrt64\bin`, затем `C:\msys64\mingw64\bin` и стандартной папке `C:\Program Files\GTK3-Runtime Win64\bin`. При другом расположении задайте путь перед запуском:

```powershell
$env:WEASYPRINT_DLL_DIRECTORIES = 'D:\msys64\ucrt64\bin'
.\.venv\Scripts\python.exe pdf_generator.py
```

На компьютере разработки уже был установлен GTK3 Runtime, и WeasyPrint 70.0 успешно создал проверенные PDF с ним. В ограниченном окружении этот runtime выводит `Fontconfig error: No writable cache directories` и предупреждение об отсутствии HarfBuzz-Subset. Генерация проходит, кириллица и вёрстка проверены; сообщения библиотек не скрываются. Для новой установки используйте актуальную инструкцию выше.

### macOS

Официальная инструкция предлагает установить WeasyPrint через Homebrew, что также устанавливает нативные зависимости. Затем создайте окружение проекта:

```sh
brew install weasyprint
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python pdf_generator.py
```

В коде предусмотрено открытие PDF командой `open`. Запуск на macOS не проверялся.

## Работа через меню

1. Выберите `invoices.csv` или `invoices.json`.
2. Выберите `invoice.html`.
3. Выберите `INV-001` или `INV-002`.
4. Получите путь к PDF, количество позиций и итоговую сумму.

Неверный номер можно ввести повторно. `0` или `Ctrl+C` завершает работу. Файлы ищутся относительно скрипта, поэтому запуск из другой папки также поддерживается.

## Запуск без меню

```powershell
.\.venv\Scripts\python.exe pdf_generator.py --data data/invoices.csv --template templates/invoice.html --invoice-id INV-001
```

Для генерации без открытия просмотрщика:

```powershell
.\.venv\Scripts\python.exe pdf_generator.py --data data/invoices.json --template templates/invoice.html --invoice-id INV-002 --no-open
```

Параметры `--data`, `--template`, `--invoice-id` указываются вместе. Относительные пути отсчитываются от папки проекта. Сгенерированные файлы имеют ID, время и уникальный суффикс в имени, чтобы повторный запуск не перезаписывал предыдущий документ.

## Формат данных

CSV в UTF-8, разрешён BOM. Разделитель — запятая или точка с запятой. Одна строка соответствует товару; товары с одинаковым `invoice_id` объединяются в счёт. Клиент и дата внутри одного счёта должны совпадать.

| Поле | Содержание | Пример |
|---|---|---|
| invoice_id | Номер счёта | INV-001 |
| customer_name | Имя клиента | ООО «ТехноСтрой» |
| date | Дата YYYY-MM-DD | 2026-12-02 |
| product | Название товара | Бетон М300 |
| price | Цена, максимум 2 десятичных знака | 2500.00 |
| qty | Положительное количество, максимум 3 десятичных знака | 10 |

Для JSON используется список счетов с вложенными позициями:

```json
[
  {
    "invoice_id": "INV-001",
    "customer_name": "ООО «ТехноСтрой»",
    "date": "2026-12-02",
    "positions": [
      {"product": "Бетон М300", "price": "2500.00", "qty": "10"}
    ]
  }
]
```

Цена может быть нулевой; количество должно быть больше нуля. Цена и количество ограничены 1 000 000 000. Нечисловые значения, NaN, бесконечность, пропущенные поля, повторяющиеся ID счетов в JSON и противоречивые реквизиты в CSV вызывают понятную ошибку.

Сумма позиции считается через `Decimal` и округляется до копеек по правилу `ROUND_HALF_UP`. Общий итог складывается из округлённых сумм позиций. В примерах CSV и JSON совпадают: `INV-001` — 3 позиции на **47 000,00 ₽**, `INV-002` — 2 позиции на **21 500,00 ₽**. Расчёты приведены в [data/EXPECTED.md](data/EXPECTED.md).

## Шаблон и оформление

В шаблон передаётся `invoice`: `invoice_id`, `customer_name`, `date`, `display_date`, `positions`, `total`. У позиции есть `product`, `price`, `qty`, `amount`. Фильтры `money` и `quantity` форматируют числа. Jinja2 экранирует пользовательский текст и сообщает об отсутствующих полях.

Шрифт DejaVu Sans включён локально, поэтому для рендеринга не требуется загрузка шрифтов из интернета. HTML использует блок BEM `invoice` и модификаторы ячеек `--heading`, `--index`, `--product`, `--quantity`, `--money`. Семантические заголовки, подпись таблицы и `scope="col"` описывают её структуру. Для печати настроен A4, повторение заголовка таблицы, сохранение целых строк и размещение итога рядом с последними товарами; для узкого экранного просмотра уменьшаются отступы ячеек.

## Проверки

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

14 тестов проверяют группировку, совпадение CSV/JSON, суммы и округление, ошибочные данные, меню, экранирование HTML и содержимое PDF. Дополнительно проверяется многостраничный документ из 40 позиций: заголовок повторяется, все позиции присутствуют, итог равен 804,00 ₽. Этот PDF сохраняется в `tmp/pdf-checks` для визуального просмотра.

Фактические результаты, визуальная проверка и статус платформ записаны в [VERIFICATION.md](VERIFICATION.md).

## Файлы проекта

```text
pdf_generator.py       Программа
requirements.txt      Зависимости программы
requirements-dev.txt  Дополнительная зависимость для проверок PDF
PROMPT.md             Промпт и уточнения
CHECKLIST.md          Ход выполнения домашнего задания
data/                 CSV, JSON и ожидаемые суммы
templates/            HTML-шаблон
assets/fonts/         Шрифты и лицензия
output/               Новые PDF при запуске
examples/             Проверенные PDF и изображения-превью
tests/                Автоматические проверки
OFFER.md              Оффер для творческой части
SUBMISSION.md         Текст ответа для сдачи
tools/package.py      Сборка архива для сдачи
```

Для сборки архива выполните `python tools/package.py`. Архив появится в `dist/pdf-check-maker-homework.zip`. Окружение Python, временные файлы и записи урока в него не включаются.

## Шрифты

DejaVu Sans и DejaVu Sans Bold взяты из [исходников Matplotlib](https://github.com/matplotlib/matplotlib/tree/main/lib/matplotlib/mpl-data/fonts/ttf). Условия распространения находятся в `assets/fonts/LICENSE_DEJAVU.txt`.

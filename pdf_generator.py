"""Консольная генерация счетов из CSV/JSON и HTML-шаблонов."""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import subprocess
import sys
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parent
CENT = Decimal('0.01')
DLL_HANDLES = []


class InvoiceError(ValueError):
    """Ошибка входных данных или выбранного сценария."""


def required_text(record: dict, key: str, where: str) -> str:
    value = record.get(key)
    if not isinstance(value, str) or not value.strip():
        raise InvoiceError(f'{where}: поле {key} должно содержать текст.')
    return value.strip()


def number(value, field: str, where: str, places: int, positive=False) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise InvoiceError(f'{where}: неверное число в поле {field}.')
    try:
        result = Decimal(str(value).strip().replace(',', '.'))
    except InvalidOperation as exc:
        raise InvoiceError(f'{where}: неверное число в поле {field}.') from exc
    if not result.is_finite() or result < 0 or (positive and result == 0):
        raise InvoiceError(f'{where}: {field} должно быть конечным '
                           f'{"положительным" if positive else "неотрицательным"} числом.')
    if result > Decimal('1000000000') or result.as_tuple().exponent < -places:
        raise InvoiceError(f'{where}: {field} не больше 1 000 000 000 '
                           f'и не больше {places} знаков после запятой.')
    return result


def metadata(record: dict, where: str) -> dict:
    if not isinstance(record, dict):
        raise InvoiceError(f'{where}: ожидается объект с реквизитами счёта.')
    result = {key: required_text(record, key, where)
              for key in ('invoice_id', 'customer_name', 'date')}
    try:
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', result['date']):
            raise ValueError
        date.fromisoformat(result['date'])
    except ValueError as exc:
        raise InvoiceError(f'{where}: дата должна быть существующей датой YYYY-MM-DD.') from exc
    return result


def position(record: dict, where: str) -> dict:
    if not isinstance(record, dict):
        raise InvoiceError(f'{where}: товар должен быть объектом.')
    product = required_text(record, 'product', where)
    price = number(record.get('price'), 'price', where, 2)
    qty = number(record.get('qty'), 'qty', where, 3, positive=True)
    return {'product': product, 'price': price, 'qty': qty,
            'amount': (price * qty).quantize(CENT, rounding=ROUND_HALF_UP)}


def finish_invoice(invoice: dict) -> dict:
    invoice['total'] = sum((p['amount'] for p in invoice['positions']), Decimal('0.00'))
    invoice['display_date'] = date.fromisoformat(invoice['date']).strftime('%d.%m.%Y')
    return invoice


def load_csv(path: Path) -> list[dict]:
    grouped = {}
    with path.open(encoding='utf-8-sig', newline='') as stream:
        header = stream.readline()
        stream.seek(0)
        reader = csv.DictReader(stream, delimiter=';' if ';' in header else ',', strict=True)
        fields = {'invoice_id', 'customer_name', 'date', 'product', 'price', 'qty'}
        if not reader.fieldnames or not fields.issubset(reader.fieldnames):
            raise InvoiceError('В CSV нужны колонки: ' + ', '.join(sorted(fields)) + '.')
        if len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise InvoiceError('В CSV повторяются названия колонок.')
        for row in reader:
            where = f'CSV, строка {reader.line_num}'
            if None in row or any(v is None for v in row.values()):
                raise InvoiceError(f'{where}: число значений не совпадает с заголовком.')
            meta = metadata(row, where)
            key = meta['invoice_id']
            if key not in grouped:
                grouped[key] = {**meta, 'positions': []}
            current = grouped[key]
            if any(current[k] != meta[k] for k in ('customer_name', 'date')):
                raise InvoiceError(f'{where}: у счёта {key} различаются клиент или дата.')
            current['positions'].append(position(row, where))
    return [finish_invoice(i) for i in grouped.values()]


def load_json(path: Path) -> list[dict]:
    with path.open(encoding='utf-8-sig') as stream:
        records = json.load(stream, parse_float=Decimal)
    if not isinstance(records, list):
        raise InvoiceError('JSON должен содержать список счетов.')
    invoices, seen = [], set()
    for index, record in enumerate(records, 1):
        where = f'JSON, счёт {index}'
        meta = metadata(record, where)
        if meta['invoice_id'] in seen:
            raise InvoiceError(f'{where}: повторяется invoice_id {meta["invoice_id"]}.')
        seen.add(meta['invoice_id'])
        positions = record.get('positions')
        if not isinstance(positions, list) or not positions:
            raise InvoiceError(f'{where}: positions должен быть непустым списком товаров.')
        items = [position(p, f'{where}, товар {n}') for n, p in enumerate(positions, 1)]
        invoices.append(finish_invoice({**meta, 'positions': items}))
    return invoices


def load_invoices(path: Path) -> list[dict]:
    try:
        if path.suffix.lower() == '.csv':
            invoices = load_csv(path)
        elif path.suffix.lower() == '.json':
            invoices = load_json(path)
        else:
            raise InvoiceError('Выберите файл .csv или .json.')
    except (OSError, UnicodeError, csv.Error, json.JSONDecodeError) as exc:
        raise InvoiceError(f'Не удалось прочитать {path.name}: {exc}') from exc
    if not invoices:
        raise InvoiceError(f'В файле {path.name} нет счетов.')
    return invoices


def money(value: Decimal) -> str:
    return f'{value:,.2f}'.replace(',', '\u00a0').replace('.', ',')


def quantity(value: Decimal) -> str:
    return format(value, 'f').rstrip('0').rstrip('.') if '.' in format(value, 'f') else str(value)


def configure_windows_dlls() -> None:
    if sys.platform != 'win32' or os.environ.get('WEASYPRINT_DLL_DIRECTORIES'):
        return
    candidates = [Path('C:/msys64/ucrt64/bin'), Path('C:/msys64/mingw64/bin'),
                  Path(os.environ.get('ProgramFiles', 'C:/Program Files')) / 'GTK3-Runtime Win64/bin']
    for folder in candidates:
        if (folder / 'libpango-1.0-0.dll').is_file():
            os.environ['WEASYPRINT_DLL_DIRECTORIES'] = str(folder)
            DLL_HANDLES.append(os.add_dll_directory(str(folder)))
            break


def render_html(invoice: dict, template_path: Path) -> str:
    try:
        from jinja2 import Environment, FileSystemLoader, StrictUndefined, TemplateError
    except ImportError as exc:
        raise InvoiceError('Установите зависимости: python -m pip install -r requirements.txt') from exc
    fonts = ROOT / 'assets' / 'fonts'
    for name in ('DejaVuSans.ttf', 'DejaVuSans-Bold.ttf'):
        if not (fonts / name).is_file():
            raise InvoiceError(f'Отсутствует шрифт assets/fonts/{name}.')
    env = Environment(loader=FileSystemLoader(str(template_path.parent)),
                      autoescape=True, undefined=StrictUndefined)
    env.filters.update(money=money, quantity=quantity)
    try:
        return env.get_template(template_path.name).render(
            invoice=invoice, font_regular_uri=(fonts / 'DejaVuSans.ttf').as_uri(),
            font_bold_uri=(fonts / 'DejaVuSans-Bold.ttf').as_uri())
    except (TemplateError, OSError) as exc:
        raise InvoiceError(f'Ошибка HTML-шаблона {template_path.name}: {exc}') from exc


def generate_pdf(invoice: dict, template_path: Path, output_dir: Path) -> Path:
    html = render_html(invoice, template_path)
    configure_windows_dlls()
    try:
        from weasyprint import HTML
    except (ImportError, OSError) as exc:
        raise InvoiceError('Не удалось загрузить WeasyPrint. Проверьте зависимости Python '
                           'и Pango/GTK; инструкция находится в README.md. ' + str(exc)) from exc
    output_dir.mkdir(parents=True, exist_ok=True)
    safe_id = re.sub(r'[^\w-]', '_', invoice['invoice_id'])[:60] or 'invoice'
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    destination = output_dir / f'invoice_{safe_id}_{stamp}_{uuid4().hex[:8]}.pdf'
    try:
        pdf = HTML(string=html, base_url=str(template_path.parent)).write_pdf()
        with destination.open('xb') as stream:
            stream.write(pdf)
    except Exception as exc:
        raise InvoiceError(f'Не удалось создать PDF: {exc}') from exc
    return destination


def open_pdf(path: Path) -> None:
    if sys.platform == 'win32':
        os.startfile(str(path.resolve()))
    elif sys.platform == 'darwin':
        subprocess.run(['open', str(path.resolve())], check=True)
    else:
        subprocess.run(['xdg-open', str(path.resolve())], check=True)


def available_files(folder: Path, suffixes: set[str]) -> list[Path]:
    return sorted((p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in suffixes),
                  key=lambda p: p.name.casefold())


def choose(title: str, options: list, labels: list[str]):
    if not options:
        raise InvoiceError(f'{title}: список пуст. Добавьте файлы в соответствующую папку.')
    print(f'\n{title}')
    for index, label in enumerate(labels, 1):
        print(f'  {index}. {label}')
    while True:
        value = input('Номер варианта (0 — выход): ').strip()
        if value == '0':
            raise KeyboardInterrupt
        try:
            selected = int(value) if value.isascii() and value.isdigit() else -1
        except ValueError:
            selected = -1
        if 1 <= selected <= len(options):
            return options[selected - 1]
        print(f'Введите целое число от 1 до {len(options)} или 0 для выхода.')


def project_path(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure') and not stream.isatty():
            stream.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description='Генератор PDF-счетов из CSV/JSON и HTML.')
    parser.add_argument('--data', help='CSV или JSON с данными')
    parser.add_argument('--template', help='HTML-шаблон')
    parser.add_argument('--invoice-id', help='ID нужного счёта')
    parser.add_argument('--no-open', action='store_true', help='Не открывать готовый PDF')
    args = parser.parse_args(argv)
    if any((args.data, args.template, args.invoice_id)) and not all((args.data, args.template, args.invoice_id)):
        parser.error('--data, --template и --invoice-id указываются вместе.')
    try:
        for folder in ('data', 'templates', 'output'):
            (ROOT / folder).mkdir(exist_ok=True)
        print('PDF-чек-мейкер · генератор счетов')
        if args.data:
            data_path, template_path = project_path(args.data), project_path(args.template)
        else:
            files = available_files(ROOT / 'data', {'.csv', '.json'})
            data_path = choose('Файл данных', files, [p.name for p in files])
            templates = available_files(ROOT / 'templates', {'.html'})
            template_path = choose('HTML-шаблон', templates, [p.name for p in templates])
        invoices = load_invoices(data_path)
        if args.invoice_id:
            invoice = next((i for i in invoices if i['invoice_id'] == args.invoice_id), None)
            if invoice is None:
                raise InvoiceError(f'Счёт {args.invoice_id} не найден в {data_path.name}.')
        else:
            invoice = choose('Счёт', invoices,
                             [f'{i["invoice_id"]} — {i["customer_name"]}' for i in invoices])
        destination = generate_pdf(invoice, template_path, ROOT / 'output')
        print(f'Создан PDF: {destination}')
        print(f'Позиций: {len(invoice["positions"])}. Итого: {money(invoice["total"])} ₽')
        if not args.no_open:
            try:
                open_pdf(destination)
                print('Документ передан системной программе просмотра.')
            except (OSError, subprocess.SubprocessError) as exc:
                print(f'PDF сохранён, но автоматически открыть его не удалось: {exc}', file=sys.stderr)
        return 0
    except (KeyboardInterrupt, EOFError):
        print('\nРабота отменена.')
        return 0
    except (InvoiceError, OSError) as exc:
        print(f'Ошибка: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())

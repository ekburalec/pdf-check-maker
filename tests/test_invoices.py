import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pdf_generator as app


class InvoiceTests(unittest.TestCase):
    def test_csv_and_json_have_identical_invoices_and_expected_totals(self):
        csv = app.load_invoices(app.ROOT / 'data/invoices.csv')
        json = app.load_invoices(app.ROOT / 'data/invoices.json')
        self.assertEqual(csv, json)
        self.assertEqual([i['total'] for i in csv], [Decimal('47000.00'), Decimal('21500.00')])
        self.assertEqual([len(i['positions']) for i in csv], [3, 2])
        self.assertEqual([p['amount'] for p in csv[0]['positions']],
                         [Decimal('25000.00'), Decimal('6000.00'), Decimal('16000.00')])
        self.assertNotIn('Лампа', ' '.join(p['product'] for p in csv[0]['positions']))

    def test_half_kopeck_is_rounded_before_total(self):
        item = app.position({'product': 'Товар', 'price': '0.05', 'qty': '0.1'}, 'пример')
        self.assertEqual(item['amount'], Decimal('0.01'))
        invoice = {'date': '2026-12-02', 'positions': [item, item]}
        self.assertEqual(app.finish_invoice(invoice)['total'], Decimal('0.02'))

    def test_invalid_prices_and_quantities_are_rejected(self):
        for field, value in [('price', 'NaN'), ('price', 'Infinity'), ('price', '-1'),
                             ('price', '1.001'), ('price', True), ('price', 'текст'),
                             ('qty', '0'), ('qty', '-2'), ('qty', '0.0001')]:
            with self.subTest(field=field, value=value):
                row = {'product': 'Товар', 'price': '10', 'qty': '1', field: value}
                with self.assertRaises(app.InvoiceError):
                    app.position(row, 'пример')

    def test_csv_supports_bom_semicolon_and_decimal_comma(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'data.csv'
            path.write_text('invoice_id;customer_name;date;product;price;qty\n'
                            'A;Клиент;2026-12-02;Товар;12,50;2\n', encoding='utf-8-sig')
            self.assertEqual(app.load_invoices(path)[0]['total'], Decimal('25.00'))

    def test_csv_rejects_mixed_customer_for_one_invoice(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'data.csv'
            path.write_text('invoice_id,customer_name,date,product,price,qty\n'
                            'A,Первый,2026-12-02,Товар,10,1\n'
                            'A,Второй,2026-12-02,Товар,10,1\n', encoding='utf-8')
            with self.assertRaisesRegex(app.InvoiceError, 'различаются'):
                app.load_invoices(path)

    def test_corrupt_missing_and_empty_data_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'broken.json'
            for content in ['{', '[]', '{}', '[{}]', '[{"invoice_id": "A"}]']:
                path.write_text(content, encoding='utf-8')
                with self.subTest(content=content), self.assertRaises(app.InvoiceError):
                    app.load_invoices(path)
            with self.assertRaises(app.InvoiceError):
                app.load_invoices(Path(folder) / 'missing.csv')

    def test_duplicate_json_invoice_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'data.json'
            source = json.loads((app.ROOT / 'data/invoices.json').read_text(encoding='utf-8'))
            path.write_text(json.dumps([source[0], source[0]]), encoding='utf-8')
            with self.assertRaisesRegex(app.InvoiceError, 'повторяется'):
                app.load_invoices(path)

    def test_invalid_calendar_date_is_rejected(self):
        with self.assertRaisesRegex(app.InvoiceError, 'дата'):
            app.metadata({'invoice_id': 'A', 'customer_name': 'Клиент', 'date': '2026-02-30'}, 'пример')

    def test_template_escapes_customer_and_keeps_only_selected_items(self):
        invoice = app.load_invoices(app.ROOT / 'data/invoices.csv')[0]
        invoice['customer_name'] = '<script>alert(1)</script>'
        html = app.render_html(invoice, app.ROOT / 'templates/invoice.html')
        self.assertIn('&lt;script&gt;', html)
        self.assertNotIn('<script>', html)
        self.assertIn('47\u00a0000,00', html)
        self.assertNotIn('Лампа', html)

    def test_missing_template_field_has_clear_error(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'bad.html'
            path.write_text('{{ invoice.missing_field }}', encoding='utf-8')
            with self.assertRaisesRegex(app.InvoiceError, 'Ошибка HTML-шаблона'):
                app.render_html({}, path)

    def test_menu_reprompts_and_supports_cancel_and_empty_folder(self):
        with patch('builtins.input', side_effect=['ошибка', '9' * 5000, '9', '2']), redirect_stdout(io.StringIO()):
            self.assertEqual(app.choose('Выбор', ['a', 'b'], ['A', 'B']), 'b')
        with patch('builtins.input', return_value='0'), redirect_stdout(io.StringIO()):
            with self.assertRaises(KeyboardInterrupt):
                app.choose('Выбор', ['a'], ['A'])
        with self.assertRaisesRegex(app.InvoiceError, 'список пуст'):
            app.choose('Файл данных', [], [])

    def test_unknown_invoice_fails_without_generating_pdf(self):
        with patch.object(app, 'generate_pdf') as generate, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            code = app.main(['--data', 'data/invoices.csv', '--template', 'templates/invoice.html',
                             '--invoice-id', 'MISSING', '--no-open'])
        self.assertEqual(code, 1)
        generate.assert_not_called()


if __name__ == '__main__':
    unittest.main()

import tempfile
import re
import unittest
from decimal import Decimal
from pathlib import Path

from pypdf import PdfReader

import pdf_generator as app


class PDFTests(unittest.TestCase):
    def test_pdf_contents_for_each_invoice_in_both_formats(self):
        with tempfile.TemporaryDirectory() as folder:
            for suffix in ('csv', 'json'):
                for invoice in app.load_invoices(app.ROOT / f'data/invoices.{suffix}'):
                    with self.subTest(format=suffix, invoice=invoice['invoice_id']):
                        pdf = app.generate_pdf(invoice, app.ROOT / 'templates/invoice.html', Path(folder))
                        reader = PdfReader(pdf)
                        self.assertEqual(len(reader.pages), 1)
                        text = reader.pages[0].extract_text().replace('\u00a0', ' ')
                        self.assertIn(invoice['customer_name'], text)
                        self.assertIn(invoice['invoice_id'], text)
                        self.assertIn(app.money(invoice['total']).replace('\u00a0', ' '), text)
                        self.assertNotIn('{{', text)
                        self.assertNotIn('\ufffd', text)
                        if invoice['invoice_id'] == 'INV-001':
                            self.assertIn('Бетон М300', text)
                            self.assertNotIn('Выключатель', text)
                        else:
                            self.assertIn('Выключатель', text)
                            self.assertNotIn('Бетон', text)
                            self.assertIn('освещения', text)
                            self.assertIn('помещений', text)

    def test_long_table_has_repeated_headers_and_all_positions(self):
        invoice = {'invoice_id': 'PAGES', 'customer_name': 'Тест переноса страниц',
                   'date': '2026-12-02', 'positions': [
                       app.position({'product': f'Тестовая товарная позиция номер {n:02} для многостраничного документа',
                                     'price': '10.05', 'qty': '2'}, 'тест')
                       for n in range(1, 41)]}
        app.finish_invoice(invoice)
        self.assertEqual(invoice['total'], Decimal('804.00'))
        # Оставляем PDF в tmp для визуальной проверки всех страниц.
        pdf = app.generate_pdf(invoice, app.ROOT / 'templates/invoice.html', app.ROOT / 'tmp/pdf-checks')
        reader = PdfReader(pdf)
        self.assertGreater(len(reader.pages), 1)
        texts = [page.extract_text() for page in reader.pages]
        self.assertTrue(all('Наименование' in text for text in texts))
        normalized = re.sub(r'\s+', ' ', '\n'.join(texts))
        for n in range(1, 41):
            self.assertIn(f'номер {n:02}', normalized)
        self.assertIn('804,00', texts[-1])


if __name__ == '__main__':
    unittest.main()

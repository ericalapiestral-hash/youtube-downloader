"""Run real document conversions with LibreOffice and rhwp before a release."""

import csv
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from xml.etree import ElementTree
from zipfile import ZipFile

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtGui import QImage
from PySide6.QtPdf import QPdfDocument
from PySide6.QtWidgets import QApplication

import conversion_tools
import file_convert

ODF_OFFICE = 'urn:oasis:names:tc:opendocument:xmlns:office:1.0'
ODF_TEXT = 'urn:oasis:names:tc:opendocument:xmlns:text:1.0'
ODF_TABLE = 'urn:oasis:names:tc:opendocument:xmlns:table:1.0'
ODF_DRAW = 'urn:oasis:names:tc:opendocument:xmlns:drawing:1.0'
ODF_SVG = 'urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0'
ODF_MANIFEST = 'urn:oasis:names:tc:opendocument:xmlns:manifest:1.0'


def write_odf(path, family, body):
    mimetype = 'application/vnd.oasis.opendocument.' + family
    manifest = (f'<manifest:manifest xmlns:manifest="{ODF_MANIFEST}" manifest:version="1.2">'
                f'<manifest:file-entry manifest:full-path="/" manifest:media-type="{mimetype}"/>'
                '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>'
                '</manifest:manifest>')
    content = (f'<office:document-content xmlns:office="{ODF_OFFICE}" xmlns:text="{ODF_TEXT}"'
               f' xmlns:table="{ODF_TABLE}" xmlns:draw="{ODF_DRAW}" xmlns:svg="{ODF_SVG}" office:version="1.2">'
               f'<office:body><office:{family}>{body}</office:{family}></office:body></office:document-content>')
    with ZipFile(path, 'w') as archive:
        archive.writestr('mimetype', mimetype)
        archive.writestr('content.xml', content)
        archive.writestr('META-INF/manifest.xml', manifest)


class DocumentConversionChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.tools = conversion_tools.tool_paths()
        for kind in ('office', 'hangul'):
            if not cls.tools[kind]:
                raise RuntimeError(f'{conversion_tools.TOOL_NAMES[kind]} is required for the conversion checks.')

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='connector-document-check-')
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.destination = self.root / '변환 결과'

    def convert(self, path, target):
        before = path.read_bytes()
        outputs = file_convert.convert(path, target, self.destination, self.tools, subprocess.Popen,
                                       lambda: False, lambda _: None)
        self.assertEqual(path.read_bytes(), before)
        self.assertTrue(outputs)
        self.assertTrue(all(result.stat().st_size > 0 and result.suffix == '.' + target for result in outputs))
        self.assertFalse(list(self.destination.glob('.connector-convert-*')))
        return outputs

    def test_hwp_hwpx_and_pdf(self):
        subprocess.run([self.tools['hangul'], 'gen-pua'], cwd=self.root, check=True, timeout=30, capture_output=True)
        hwp = self.root / '한글_문서.hwp'
        (self.root / 'output' / 'pua-test.hwp').rename(hwp)
        [hwpx] = self.convert(hwp, 'hwpx')
        with ZipFile(hwpx) as archive:
            self.assertIn('Contents/section0.xml', archive.namelist())
        [roundtrip] = self.convert(hwpx, 'hwp')
        self.assertTrue(roundtrip.read_bytes().startswith(bytes.fromhex('d0cf11e0a1b11ae1')))
        [text] = self.convert(roundtrip, 'txt')
        self.assertIn('PUA 회귀 검증', text.read_text(encoding='utf-8-sig'))
        [pdf] = self.convert(hwpx, 'pdf')
        self.assertTrue(pdf.read_bytes().startswith(b'%PDF-'))
        [picture] = self.convert(pdf, 'png')
        self.assertGreater(QImage(str(picture)).width(), 500)

    def test_powerpoint_editable_and_pdf_outputs(self):
        slides = []
        for label in ('첫 번째 페이지', '두 번째 페이지'):
            slides.append(f'<draw:page draw:name="{label}">'
                          f'<draw:frame svg:x="2cm" svg:y="2cm" svg:width="15cm" svg:height="3cm">'
                          f'<draw:text-box><text:p>{label}</text:p></draw:text-box></draw:frame></draw:page>')
        odp = self.root / '발표 자료.odp'
        write_odf(odp, 'presentation', ''.join(slides))
        [pptx] = self.convert(odp, 'pptx')
        with ZipFile(pptx) as archive:
            self.assertIn('두 번째 페이지', archive.read('ppt/slides/slide2.xml').decode('utf-8'))
        [ppt] = self.convert(pptx, 'ppt')
        [pdf] = self.convert(ppt, 'pdf')
        document = QPdfDocument()
        self.assertEqual(document.load(str(pdf)), QPdfDocument.Error.None_)
        self.assertEqual(document.pageCount(), 2)
        document.close()
        images = self.convert(pptx, 'jpg')
        self.assertEqual(len(images), 2)
        self.assertTrue(all(not QImage(str(path)).isNull() for path in images))

    def test_excel_saves_every_sheet_and_preserves_korean_csv(self):
        sheet = '<table:table table:name="{}"><table:table-row><table:table-cell office:value-type="string"><text:p>{}</text:p></table:table-cell></table:table-row></table:table>'
        ods = self.root / '워크북.ods'
        write_odf(ods, 'spreadsheet', sheet.format('서울', '첫 셀') + sheet.format('부산', '둘째 셀'))
        [xlsx] = self.convert(ods, 'xlsx')
        files = self.convert(xlsx, 'csv')
        self.assertEqual(len(files), 2)
        self.assertEqual({next(csv.reader(path.read_text(encoding='utf-8-sig').splitlines()))[0] for path in files},
                         {'첫 셀', '둘째 셀'})

        legacy = self.root / '상품.csv'
        legacy.write_bytes('품목,수량\n한글,18\n'.encode('cp949'))
        [book] = self.convert(legacy, 'xlsx')
        [csv_again] = self.convert(book, 'csv')
        self.assertIn(['한글', '18'], list(csv.reader(csv_again.read_text(encoding='utf-8-sig').splitlines())))

    def test_word_docx_and_pdf_outputs(self):
        source = self.root / '업무 메모.txt'
        source.write_text('Connector 한글 테스트\n두 번째 문단\n', encoding='utf-8')
        [docx] = self.convert(source, 'docx')
        with ZipFile(docx) as archive:
            document = ElementTree.fromstring(archive.read('word/document.xml'))
        ns = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
        paragraphs = [''.join(run.text or '' for run in paragraph.iter(ns + 't'))
                      for paragraph in document.iter(ns + 'p')]
        self.assertEqual(paragraphs, ['Connector 한글 테스트', '두 번째 문단'])
        [pdf] = self.convert(docx, 'pdf')
        self.assertTrue(pdf.read_bytes().startswith(b'%PDF-'))


if __name__ == '__main__':
    unittest.main(verbosity=2)

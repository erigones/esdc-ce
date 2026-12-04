from django.http import HttpResponse
from django.conf import settings

from openpyxl import load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import PatternFill, Font, Border, Side, Alignment
from openpyxl.styles.borders import BORDER_THIN


class CellStyle:
    """A small container for the individual openpyxl style attributes."""

    def __init__(self, font, fill, border, alignment, number_format=None):
        self.font = font
        self.fill = fill
        self.border = border
        self.alignment = alignment
        self.number_format = number_format

    def apply(self, cell):
        cell.font = self.font
        cell.fill = self.fill
        cell.border = self.border
        cell.alignment = self.alignment
        cell.number_format = self.number_format or 'General'


class Excel:

    wb = None

    # Default color definitions
    header_color = 'FF000000'
    header_bgcolor = 'FF98B4D4'
    odd_row = 'FFEBEDED'
    even_row = 'FFDEDCDC'

    def load_workbook(self, filename):
        self.wb = load_workbook(filename=filename, read_only=True)

    @staticmethod
    def get_cell_style(color='FF000000', bgcolor='FFFFFFFF', font='Calibri', size=11, bold=False, italic=False,
                       underline='none', strike=False, border=None, border_style=BORDER_THIN, border_bottom=None,
                       border_bottom_style=None, horizontal='general', vertical='bottom', number_format=None):
        if not border:
            border = 'FFB6B6B4'
        if not border_bottom:
            border_bottom = border
        if not border_bottom_style:
            border_bottom_style = border_style
        return CellStyle(
            font=Font(name=font, size=size, bold=bold, italic=italic, vertAlign=None, underline=underline,
                      strike=strike, color=color),
            fill=PatternFill(patternType='solid', fgColor=bgcolor),
            border=Border(
                left=Side(border_style=border_style, color=border),
                right=Side(border_style=border_style, color=border),
                top=Side(border_style=border_style, color=border),
                bottom=Side(border_style=border_bottom_style, color=border_bottom),
            ),
            alignment=Alignment(horizontal=horizontal, vertical=vertical, text_rotation=0, wrap_text=False,
                                shrink_to_fit=False, indent=0),
            number_format=number_format,
        )

    @classmethod
    def update_cell(cls, sheet, ci, ri, value, color='FF000000', bgcolor='FFFFFFFF', font='Calibri', size=11,
                    bold=False, italic=False, underline='none', strike=False, border=None, border_style=BORDER_THIN,
                    horizontal='general', vertical='bottom', number_format=None, comment=None, author=None):
        cell = sheet[ci + str(ri)]
        if color:
            cls.get_cell_style(color=color, bgcolor=bgcolor, font=font, size=size,
                               bold=bold, italic=italic, underline=underline, strike=strike,
                               border=border, border_style=border_style,
                               horizontal=horizontal, vertical=vertical,
                               number_format=number_format).apply(cell)
        if comment:
            if not author:
                author = settings.COMPANY_NAME
            cell.comment = Comment(comment, author)
        cell.value = value

    def set_row_color(self, sheet, row, header, color='FF000000', bgcolor='FFFFFFFF'):
        for idx, item in enumerate(header):
            cell = sheet[str(chr(idx + ord('A'))) + str(row)]
            self.get_cell_style(color=color, bgcolor=bgcolor).apply(cell)
        return row

    def clean_sheet(self, sheet, header, ignore_rows=0):
        """
        Clean all data in the sheet, by default leave header
        """
        for idx, column in enumerate(sheet.columns):
            if idx == len(header):
                break
            row = 0
            for cell in column:
                if row >= ignore_rows:
                    cell.value = None
                    self.get_cell_style().apply(cell)
                row += 1

    def offer_download(self, fname):
        response = HttpResponse(content_type='application/vms.ms-excel')
        response['Content-Disposition'] = 'attachment; filename=%s' % fname

        self.wb.save(response)
        return response

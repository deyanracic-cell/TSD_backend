import os
import random
import tempfile
from base64 import b64encode
import sys
from django.template.loader import get_template
import pdfkit
from reportlab.lib import units
from reportlab.graphics import renderPM, renderSVG
from reportlab.graphics.barcode import createBarcodeDrawing
from reportlab.graphics.shapes import Drawing
import hashlib
import binascii
from nevada.settings import SECRET_KEY, SOFT_CHEQUE_INTERFACE_PRINTER_NAME
import zpl


def get_barcode(
    value,
    width=200,
    height=50,
    barWidth=0.05 * units.inch,
    fontSize=30,
    humanReadable=False,
    rotate=None,
):
    """
    Генерация штрих-кода
    :param value: Код
    :param width: Ширина
    :param rotate: Градус поворота
    :return: объект Drawing
    """
    barcode = createBarcodeDrawing(
        "Code128",
        value=value,
        barWidth=barWidth,
        height=height * 2.6,
        fontSize=fontSize,
        humanReadable=humanReadable,
    )

    drawing_width = width
    barcode_scale = drawing_width / barcode.width
    drawing_height = barcode.height * barcode_scale

    drawing = Drawing(drawing_width, drawing_height)
    drawing.scale(barcode_scale, barcode_scale)
    drawing.add(barcode, name="barcode")

    return (
        drawing
        if rotate is None
        else rotate_barcode(rotate, drawing, drawing_height, drawing_width)
    )


def rotate_barcode(grad, drawing, drawing_height, drawing_width):
    drawing_rotated = Drawing(drawing_height, drawing_width)
    drawing_rotated.rotate(grad)
    drawing_rotated.translate(0, -drawing_height)
    drawing_rotated.add(drawing, name="drawing")
    return drawing_rotated


def get_barcode_png(value=None, width=200, rotate=None, base64=True):
    value = value or str(random.random())[2:8]
    barcode = get_barcode(value=value, width=width, rotate=rotate)
    data = renderPM.drawToString(barcode, fmt="PNG")
    if base64:
        return b64encode(data)
    return data


def get_barcode_svg(value=None, width=200, rotate=None, base64=True):
    value = value or str(random.random())[2:8]
    barcode = get_barcode(value=value, width=width, rotate=rotate)
    data = renderSVG.drawToString(barcode)
    if base64:
        return b64encode(data)
    return data


def printing_win(file_path, printer_name=None):
    import win32print
    import win32api

    win32api.ShellExecute(
        0,
        "print",
        file_path,
        '/d:"%s"' % printer_name or win32print.GetDefaultPrinter(),
        ".",
        0,
    )


def printing_linux(file_path, printer_name=None):
    print("lp -d %s %s" % (printer_name or "", file_path))
    os.system("lp -d %s %s" % (printer_name or "", file_path))


def printing_doc(file_path, printer_name=None):
    printer = printer_name if printer_name else SOFT_CHEQUE_INTERFACE_PRINTER_NAME
    return (
        printing_win(file_path, printer)
        if "win" in sys.platform
        else printing_linux(file_path, printer)
    )


def save_to_pdf(template_src, context_dict=None):
    template = get_template(template_src)
    # context = Context(context_dict)
    html = template.render(context_dict)
    pdf_file_name = tempfile.mktemp(".pdf")

    config = None

    if "win" in sys.platform:
        path_wkthmltopdf = r"C:\Program Files\wkhtmltopdf\bin\wkhtmltopdf.exe"
        config = pdfkit.configuration(wkhtmltopdf=path_wkthmltopdf)

    pdfkit.from_string(html, output_path=pdf_file_name, configuration=config)
    return pdf_file_name


def get_hash_code(str):
    """функция для получения хеша строки"""

    dk = hashlib.pbkdf2_hmac("sha1", b"%s" % str, SECRET_KEY, 100000)
    return binascii.hexlify(dk)


def print_zpl(printer_address, template, port=9100, disconnect=True):
    printer = zpl.TCPPrinter(printer_address, port=port)
    printer.send_job(template.dumpZPL())
    if disconnect:
        del printer
        return None
    else:
        return printer

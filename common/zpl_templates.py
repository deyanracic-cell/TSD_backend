from .models import ZPLLabel


class ZPLTemplates(object):
    @staticmethod
    def soft_cheque_template(barcode, price):
        label = ZPLLabel(20, 30)
        # label.unicode()
        label.origin(11, 3)
        label.append_code("^BY1")
        label.write_barcode(height=140, barcode_type="C", print_interpretation_line="N")
        # label.print_qr()
        label.write_text(barcode)
        label.endorigin()
        label.origin(0, 16)
        label.write_unicode_text(
            "Цена: %s р" % price,
            char_height=3,
            char_width=2,
            line_width=30,
            justification="C",
        )
        label.endorigin()
        label.append_code("^CI0")

        return label


class ZPLPrintable(object):
    def zpl_print(self, printer, port=9100):
        pass

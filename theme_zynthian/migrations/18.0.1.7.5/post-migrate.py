# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Hero "from [price]" (span.o_zyn_price_from) of the saved pages: the price
is now rendered on the server for each visitor (t-out). The JS that filled it
in was saving the price of whoever edited the page (e.g. 477.95 € with the
Spanish VAT instead of 395 €)."""
import json
import logging

from lxml import etree

_logger = logging.getLogger(__name__)

PRICE_EXPR = "request and request.env['website']._zyn_price_from_fmt(%s)"
DEFAULT_TEXT = "395.00 €"


def migrate(cr, version):
    cr.execute("SELECT id, arch_db FROM ir_ui_view WHERE arch_db::text LIKE %s", ("%o_zyn_price_from%",))
    for view_id, translations in cr.fetchall():
        new = {}
        for lang, arch in (translations or {}).items():
            try:
                root = etree.fromstring(arch.encode())
            except etree.XMLSyntaxError:
                _logger.warning("theme_zynthian: view %s (%s) not parsed", view_id, lang)
                continue
            changed = False
            for span in root.xpath("//*[contains(concat(' ', @class, ' '), ' o_zyn_price_from ')]"):
                if span.get("t-out"):
                    continue
                span.set("t-out", PRICE_EXPR % (span.get("data-product-template-id") or 383))
                for child in list(span):
                    span.remove(child)
                span.text = DEFAULT_TEXT
                changed = True
            if changed:
                new[lang] = etree.tostring(root, encoding="unicode")
        if new:
            translations.update(new)
            cr.execute("UPDATE ir_ui_view SET arch_db = %s WHERE id = %s", (json.dumps(translations), view_id))
            _logger.info("theme_zynthian: hero price rendered on the server in view %s", view_id)

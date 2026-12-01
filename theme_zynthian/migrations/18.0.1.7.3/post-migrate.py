# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Home pages edited from the website builder (not updated by the theme):
- "Get your V5.1 · from [price]": link to the kit page, single space before
  the price (the saved price started with a non-breaking space);
- FAQ: new question linking to the "Shipping to the United States" page."""
import json
import logging

from lxml import etree

_logger = logging.getLogger(__name__)

KIT_URL = "/shop/zynthian-v5-1-kit-383"
SHIPPING_US_URL = "/shipping-to-the-us"

FAQ_ITEM = (
    '<div class="accordion-item position-relative z-1" data-name="Accordion Item">'
    '<button type="button" id="zyn_faq_button_6" class="accordion-header accordion-button collapsed'
    ' justify-content-between gap-2 bg-transparent h6-fs fw-bold text-decoration-none text-reset'
    ' transition-none" data-bs-target="#zyn_faq_tab_6" aria-controls="zyn_faq_tab_6"'
    ' data-bs-toggle="collapse" aria-expanded="false">'
    '<span class="flex-grow-1">How much will I pay on delivery in the US?</span></button>'
    '<div id="zyn_faq_tab_6" class="accordion-collapse collapse" data-bs-parent="#zyn_faq_accordion"'
    ' role="region" aria-labelledby="zyn_faq_button_6"><div class="accordion-body">'
    "<p>Around 13–15% of the order value: a 10% import duty, the US Customs fee and the carrier's"
    ' handling fee. <a href="' + SHIPPING_US_URL + '">See how it works</a>.</p>'
    "</div></div></div>"
)


def _clean(text):
    return (text or "").replace("&nbsp;", " ").replace("\xa0", " ")


def _fix(root):
    changed = False
    # Hero button
    for span in root.xpath("//a[.//span[contains(concat(' ', @class, ' '), ' o_zyn_price_from ')]]"
                           "//span[contains(concat(' ', @class, ' '), ' o_zyn_price_from ')]"):
        link = span.xpath("ancestor::a[1]")[0]
        if link.get("href") != KIT_URL:
            link.set("href", KIT_URL)
            changed = True
        price = _clean(span.text).strip()
        if price and price != span.text:
            span.text = price
            changed = True
        prev = span.getprevious()
        holder_text = prev.tail if prev is not None else link.text
        fixed = _clean(holder_text).rstrip() + " " if holder_text else holder_text
        if fixed != holder_text:
            if prev is not None:
                prev.tail = fixed
            else:
                link.text = fixed
            changed = True
    # FAQ
    for accordion in root.xpath("//*[@id='zyn_faq_accordion']"):
        if accordion.xpath(".//*[@id='zyn_faq_button_6'] | .//a[@href='%s']" % SHIPPING_US_URL):
            continue
        item = etree.fromstring(FAQ_ITEM)
        after = accordion.xpath("./*[.//*[@id='zyn_faq_tab_2']]")
        if after:
            after[0].addnext(item)
            item.tail = after[0].tail
        else:
            accordion.append(item)
        changed = True
    return changed


def migrate(cr, version):
    cr.execute(
        "SELECT id, arch_db FROM ir_ui_view WHERE arch_db::text LIKE %s OR arch_db::text LIKE %s",
        ("%o_zyn_price_from%", "%zyn_faq_accordion%"),
    )
    for view_id, translations in cr.fetchall():
        new = {}
        for lang, arch in (translations or {}).items():
            try:
                root = etree.fromstring(arch.encode())
            except etree.XMLSyntaxError:
                _logger.warning("theme_zynthian: view %s (%s) not parsed", view_id, lang)
                continue
            if _fix(root):
                new[lang] = etree.tostring(root, encoding="unicode")
        if new:
            translations.update(new)
            cr.execute("UPDATE ir_ui_view SET arch_db = %s WHERE id = %s", (json.dumps(translations), view_id))
            _logger.info("theme_zynthian: home button / FAQ updated in view %s", view_id)

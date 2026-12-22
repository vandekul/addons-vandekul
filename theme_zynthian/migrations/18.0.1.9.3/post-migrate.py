# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Home page FAQ, in the website copies already in the database: the
"Does it get hot?" question is removed and the CR2032 battery is optional."""
import json
import logging

from lxml import etree

_logger = logging.getLogger(__name__)

OLD_CR2032 = (
    "A microSD card and a CR2032 battery, which are not included. "
)
NEW_CR2032 = (
    "A microSD card, which is not included. The CR2032 battery is optional: "
    "it only keeps the clock running while the Zynthian is unplugged. "
)
HOT_ITEM = (
    "//div[contains(concat(' ', normalize-space(@class), ' '), ' accordion-item ')]"
    "[.//span[normalize-space()='Does it get hot?']]"
)


def _remove_hot_item(arch):
    if "Does it get hot?" not in arch:
        return arch
    root = etree.fromstring(arch)
    items = root.xpath(HOT_ITEM)
    for item in items:
        prev, parent = item.getprevious(), item.getparent()
        # keep the whitespace that followed the removed item
        if item.tail:
            if prev is not None:
                prev.tail = item.tail
            else:
                parent.text = item.tail
        parent.remove(item)
    return etree.tostring(root, encoding="unicode") if items else arch


def migrate(cr, version):
    cr.execute(
        """SELECT id, arch_db FROM ir_ui_view
            WHERE website_id IS NOT NULL
              AND (arch_db::text LIKE %s OR arch_db::text LIKE %s)""",
        ("%Does it get hot?%", "%" + OLD_CR2032 + "%"),
    )
    for view_id, arch_db in cr.fetchall():
        new = {}
        for lang, arch in arch_db.items():
            if arch:
                arch = _remove_hot_item(arch.replace(OLD_CR2032, NEW_CR2032))
            new[lang] = arch
        if new != arch_db:
            cr.execute("UPDATE ir_ui_view SET arch_db = %s WHERE id = %s", (json.dumps(new), view_id))
            _logger.info("theme_zynthian: home FAQ updated in view %s", view_id)

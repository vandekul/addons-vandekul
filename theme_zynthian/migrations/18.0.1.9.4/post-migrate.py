# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Home page: new hero, "Designed for stage. Built to last" and buy block.

The website copies of the home page and of the snippets (edited with the
website builder, so not reloaded from the files) get the three sections as
they are now in the module files. The buy block no longer needs its t-set
(prices, attribute values): they are removed from the page copy."""
import json
import logging
from os import path

from lxml import etree

_logger = logging.getLogger(__name__)

SNIPPETS = ("s_zyn_hero", "s_zyn_lasting", "s_zyn_buy")
BUY_TSETS = {"zyn_kit", "zyn_ptavs", "zyn_ptav_kit", "zyn_ptav_assembly", "zyn_info", "zyn_base", "zyn_extra"}
VIEWS_DIR = path.join(path.dirname(__file__), "..", "..", "views")


def _sections(file_name):
    tree = etree.parse(path.join(VIEWS_DIR, file_name))
    return {
        name: tree.xpath(f"//section[@data-snippet='{name}']")[0]
        for name in SNIPPETS
    }


def _update(arch, sections):
    root = etree.fromstring(arch)
    changed = False
    for name, new in sections.items():
        for old in root.xpath(f"//section[@data-snippet='{name}']"):
            if name == "s_zyn_buy":
                # t-set right before the buy block, only used by the old one
                prev = old.getprevious()
                while prev is not None and prev.tag == "t" and prev.get("t-set") in BUY_TSETS:
                    before = prev.getprevious()
                    prev.getparent().remove(prev)
                    prev = before
            replacement = etree.fromstring(etree.tostring(new))
            replacement.tail = old.tail
            old.getparent().replace(old, replacement)
            changed = True
    return etree.tostring(root, encoding="unicode") if changed else arch


def migrate(cr, version):
    page_sections = _sections("pages/home_hardware.xml")
    snippet_sections = _sections("snippets/s_zyn_home.xml")
    cr.execute(
        """SELECT id, key, arch_db FROM ir_ui_view
            WHERE website_id IS NOT NULL
              AND (key = 'theme_zynthian.page_home_hardware_view'
                   OR key IN %s)""",
        (tuple(f"theme_zynthian.{name}" for name in SNIPPETS),),
    )
    for view_id, key, arch_db in cr.fetchall():
        sections = page_sections if key.endswith("page_home_hardware_view") else snippet_sections
        new = {lang: _update(arch, sections) if arch else arch for lang, arch in arch_db.items()}
        if new != arch_db:
            cr.execute("UPDATE ir_ui_view SET arch_db = %s WHERE id = %s", (json.dumps(new), view_id))
            _logger.info("theme_zynthian: home sections updated in view %s (%s)", view_id, key)

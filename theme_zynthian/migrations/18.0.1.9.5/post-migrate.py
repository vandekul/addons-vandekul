# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Home page hero and FAQ, "Other Products", duties pages unpublished.

- The website copies of the home page and of the snippets (edited with the
  website builder, so not reloaded from the files) get the hero and the FAQ
  as they are now in the module files, and "Complete your rig" becomes
  "Other Products".
- The import costs are no longer estimated (only a generic note on the
  payment step): the /shipping-to-* pages are unpublished and the links to
  them are removed from the "What held you back" page."""
import json
import logging
import re
from os import path

from lxml import etree

_logger = logging.getLogger(__name__)

SNIPPETS = ("s_zyn_hero", "s_zyn_faq")
VIEWS_DIR = path.join(path.dirname(__file__), "..", "..", "views")
DUTIES_URLS = ("/shipping-to-the-us", "/shipping-to-the-uk", "/shipping-to-brazil")


def _sections(file_name):
    tree = etree.parse(path.join(VIEWS_DIR, file_name))
    return {name: tree.xpath(f"//section[@data-snippet='{name}']")[0] for name in SNIPPETS}


def _update(arch, sections):
    root = etree.fromstring(arch)
    for name, new in sections.items():
        for old in root.xpath(f"//section[@data-snippet='{name}']"):
            replacement = etree.fromstring(etree.tostring(new))
            replacement.tail = old.tail
            old.getparent().replace(old, replacement)
    arch = etree.tostring(root, encoding="unicode")
    return arch.replace(">Complete your rig<", ">Other Products<")


def _held_back(arch):
    # buttons to the duties pages
    arch = re.sub(r'\s*<a t-if="reason == \'customs\'" href="/shipping-to-[^"]*"[^>]*>[^<]*</a>', "", arch)
    arch = arch.replace(
        "Since July 2026, orders to the US ship DAP: import duties are paid on delivery. "
        "We've explained how it works, step by step.",
        "Orders to the US ship DAP: import duties and taxes, if any, are paid on delivery. "
        "Write to us if you have any question.",
    )
    return arch.replace(
        " Shipping to the US or the UK? Check how duties and fees work for your country below.", ""
    )


def _write(cr, view_id, key, arch_db, func):
    new = {lang: func(arch) if arch else arch for lang, arch in arch_db.items()}
    if new != arch_db:
        cr.execute("UPDATE ir_ui_view SET arch_db = %s WHERE id = %s", (json.dumps(new), view_id))
        _logger.info("theme_zynthian: view %s (%s) updated", view_id, key)


def migrate(cr, version):
    page_sections = _sections("pages/home_hardware.xml")
    snippet_sections = _sections("snippets/s_zyn_home.xml")
    cr.execute(
        """SELECT id, key, arch_db FROM ir_ui_view
            WHERE website_id IS NOT NULL
              AND (key = 'theme_zynthian.page_home_hardware_view'
                   OR key IN ('theme_zynthian.s_zyn_hero', 'theme_zynthian.s_zyn_faq', 'theme_zynthian.s_zyn_rig'))"""
    )
    for view_id, key, arch_db in cr.fetchall():
        if key.endswith("page_home_hardware_view"):
            sections = page_sections
        else:
            sections = {k: v for k, v in snippet_sections.items() if key.endswith(k)}
        _write(cr, view_id, key, arch_db, lambda arch, s=sections: _update(arch, s))

    cr.execute("SELECT id, key, arch_db FROM ir_ui_view WHERE key = 'website.what-held-you-back'")
    for view_id, key, arch_db in cr.fetchall():
        _write(cr, view_id, key, arch_db, _held_back)

    cr.execute(
        """UPDATE website_page SET is_published = false, website_indexed = false
            WHERE url IN %s RETURNING url""",
        (DUTIES_URLS,),
    )
    for (url,) in cr.fetchall():
        _logger.info("theme_zynthian: page %s unpublished", url)

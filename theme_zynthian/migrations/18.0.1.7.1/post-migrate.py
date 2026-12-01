# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Newsletter forms saved with Odoo 16 (product descriptions, saved snippets,
pages) have no .js_subscribe_wrap / .js_subscribed_wrap: the Odoo 18 widget
(website_mass_mailing) then crashes on page load. Convert them."""
import json
import logging

from lxml import etree, html

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

THANKS = (
    '<div class="js_subscribed_wrap d-none">'
    '<p class="h4-fs text-center text-success">'
    '<i class="fa fa-check-circle-o" role="img"></i> Thanks for registering!</p></div>'
)


def _has_class(el, cls):
    return cls in (el.get("class") or "").split()


def _fix_tree(root):
    changed = False
    for form in root.iter():
        if not isinstance(form.tag, str) or not _has_class(form, "js_subscribe"):
            continue
        if any(_has_class(el, "js_subscribe_wrap") for el in form.iter() if isinstance(el.tag, str)):
            continue
        # old "Thanks" button
        for btn in [el for el in form.iter() if isinstance(el.tag, str) and _has_class(el, "js_subscribed_btn")]:
            if btn.tail:
                prev = btn.getprevious()
                if prev is not None:
                    prev.tail = (prev.tail or "") + btn.tail
                else:
                    btn.getparent().text = (btn.getparent().text or "") + btn.tail
            btn.getparent().remove(btn)
        wrap = etree.Element("div", {"class": "js_subscribe_wrap"})
        wrap.text, form.text = form.text, None
        for child in list(form):
            wrap.append(child)
        form.append(html.fragment_fromstring(THANKS))
        form.append(wrap)
        changed = True
    return changed


def _fix_html(value):
    if not value or "js_subscribe" not in value or "js_subscribe_wrap" in value:
        return None
    root = html.fragment_fromstring(value, create_parent="div")
    if not _fix_tree(root):
        return None
    return (root.text or "") + "".join(
        html.tostring(child, encoding="unicode") for child in root
    )


def _fix_arch(value):
    if not value or "js_subscribe" not in value or "js_subscribe_wrap" in value:
        return None
    root = etree.fromstring(value.encode())
    if not _fix_tree(root):
        return None
    return etree.tostring(root, encoding="unicode")


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    cr.execute(
        "SELECT id FROM product_template WHERE website_description::text LIKE %s",
        ("%js_subscribe%",),
    )
    for (tmpl_id,) in cr.fetchall():
        cr.execute("SELECT website_description FROM product_template WHERE id = %s", (tmpl_id,))
        translations = cr.fetchone()[0] or {}
        new = {lang: _fix_html(val) for lang, val in translations.items()}
        if any(new.values()):
            translations.update({lang: val for lang, val in new.items() if val})
            cr.execute(
                "UPDATE product_template SET website_description = %s WHERE id = %s",
                (json.dumps(translations), tmpl_id),
            )
            _logger.info("theme_zynthian: newsletter form converted in product %s", tmpl_id)

    cr.execute("SELECT id, arch_db FROM ir_ui_view WHERE arch_db::text LIKE %s", ("%js_subscribe%",))
    for view_id, translations in cr.fetchall():
        try:
            new = {lang: _fix_arch(val) for lang, val in (translations or {}).items()}
        except etree.XMLSyntaxError:
            _logger.warning("theme_zynthian: view %s not parsed, newsletter form left as is", view_id)
            continue
        if any(new.values()):
            translations.update({lang: val for lang, val in new.items() if val})
            cr.execute("UPDATE ir_ui_view SET arch_db = %s WHERE id = %s", (json.dumps(translations), view_id))
            _logger.info("theme_zynthian: newsletter form converted in view %s", view_id)
    env.registry.clear_cache("templates")

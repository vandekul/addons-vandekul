# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Same changes as the theme templates in the website copies already in the
database (pages and blocks edited with the website builder, product
descriptions):

- home page hero: title without ", not like a toy/gadget" and the picture
  linked to the V5.1 kit;
- V5.1 build video: back to dtdIqBiWdjk (was qtkk9Dkjmqk);
- kits are prepared in 1-5 days (was 7-14).

The assembly service banner view and its assets are removed by the update
itself (no longer in the module data)."""
import json
import logging
import re

_logger = logging.getLogger(__name__)

KIT_URL = "/shop/zynthian-v5-1-kit-383#attribute_values=48,22"
HERO_IMG = re.compile(
    r'(?<!<a href="' + re.escape(KIT_URL) + r'" class="o_zyn_hero_link">)'
    r'(\s*)(<img [^>]*src="/theme_zynthian/static/src/img/home/v51_front_perspective\.jpg"[^>]*>)'
)


def _replace(text):
    text = text.replace(
        "https://www.youtube.com/watch?v=qtkk9Dkjmqk",
        "https://youtu.be/dtdIqBiWdjk?si=0TjaXGb3TGzBaf9f",
    ).replace("qtkk9Dkjmqk", "dtdIqBiWdjk")
    text = re.sub(r",\s*not like a (toy|gadget)\.", ".", text)
    text = text.replace("up to 7–14 days", "1–5 days")
    text = re.sub(r"(?<![\d.])7([–-])14(?!\d)", r"1\g<1>5", text)
    if "v51_front_perspective.jpg" in text and "o_zyn_hero_link" not in text:
        text = HERO_IMG.sub(
            lambda m: f'{m.group(1)}<a href="{KIT_URL}" class="o_zyn_hero_link">{m.group(2)}</a>',
            text,
            count=1,
        )
    return text


def _update_jsonb(cr, table, column, where, params=()):
    cr.execute(f"SELECT id, {column} FROM {table} WHERE {where}", params)
    for rec_id, value in cr.fetchall():
        new = {lang: _replace(text) if text else text for lang, text in value.items()}
        if new != value:
            cr.execute(
                f"UPDATE {table} SET {column} = %s WHERE id = %s",
                (json.dumps(new), rec_id),
            )
            _logger.info("theme_zynthian: %s %s updated", table, rec_id)


def migrate(cr, version):
    pattern = r"(qtkk9Dkjmqk|7[–-]14|not like a (toy|gadget)|v51_front_perspective\.jpg)"
    # website copies only: the module views are reloaded from the files
    _update_jsonb(cr, "ir_ui_view", "arch_db", "website_id IS NOT NULL AND arch_db::text ~ %s", (pattern,))
    _update_jsonb(cr, "product_template", "website_description", "website_description::text ~ %s", (pattern,))

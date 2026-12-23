# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from xml.sax.saxutils import escape

from odoo import http
from odoo.http import request
from odoo.tools import html2plaintext


def _text(value, limit):
    """Plain text without newlines, cut to `limit` characters."""
    return " ".join((value or "").split())[:limit]


class ZynthianMerchantFeed(http.Controller):
    """Google Merchant Center product feed (RSS 2.0 with the ``g:`` namespace).

    One ``<item>`` per variant, with ``g:item_group_id`` = the product template, so
    Google groups the variants of a product (for example the 12 of the V5.1 kit).
    Shipping and returns are configured in the Merchant Center account.
    """

    @http.route("/google-merchant.xml", type="http", auth="public", website=True,
                sitemap=False, readonly=True)
    def google_merchant_feed(self, **kwargs):
        website = request.website
        base_url = website.get_base_url()
        icp = request.env["ir.config_parameter"].sudo()
        brand = icp.get_param("zynthian_seo_jsonld.brand") or website.name
        google_category = icp.get_param("zynthian_seo_jsonld.google_category")
        currency = website.currency_id.name
        templates = request.env["product.template"].search(
            website.sale_product_domain(), order="id"
        )
        items = []
        for template in templates:
            variants = template.product_variant_ids.filtered(
                lambda v: v.active and template._is_combination_possible(
                    v.product_template_attribute_value_ids
                )
            )
            for variant in variants:
                item = self._item(template, variant, base_url, brand, currency, google_category)
                if item:
                    items.append(item)
        xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<rss version="2.0" xmlns:g="http://base.google.com/ns/1.0">\n<channel>\n'
            "<title>%s</title>\n<link>%s</link>\n<description>%s</description>\n%s"
            "</channel>\n</rss>\n"
        ) % (escape(website.name), escape(base_url), escape(website.name), "".join(items))
        return request.make_response(
            xml, headers=[("Content-Type", "application/xml; charset=utf-8")]
        )

    def _item(self, template, variant, base_url, brand, currency, google_category):
        info = template._get_combination_info(
            combination=variant.product_template_attribute_value_ids,
            product_id=variant.id,
        )
        if info.get("prevent_zero_price_sale") or not info.get("price"):
            return ""
        values = variant.product_template_attribute_value_ids
        value_names = [v.name for v in values if v.attribute_id.display_type != "multi"]
        title = template.name
        if len(template.product_variant_ids) > 1 and value_names:
            title = "%s - %s" % (template.name, ", ".join(value_names))
        description = _text(html2plaintext(template.description_ecommerce or ""), 5000)
        description = description or _text(template.description_sale, 5000) or template.name
        sku = variant.default_code or template.default_code
        link = base_url + template.website_url
        if len(template.product_variant_ids) > 1 and values:
            link += "#attribute_values=" + ",".join(str(i) for i in values.ids)
        availability = {
            "https://schema.org/InStock": "in_stock",
            "https://schema.org/BackOrder": "backorder",
            "https://schema.org/OutOfStock": "out_of_stock",
        }[template._zyn_jsonld_availability(info, variant)]
        lines = [
            ("g:id", sku or "%s-%s" % (template.id, variant.id)),
            ("g:item_group_id", "T%s" % template.id),
            ("g:title", _text(title, 150)),
            ("g:description", description),
            ("g:link", link),
            ("g:image_link", base_url + request.website.image_url(variant, "image_1920")),
            ("g:availability", availability),
            ("g:condition", "new"),
            ("g:brand", brand),
        ]
        if info.get("has_discounted_price") and info.get("list_price") > info["price"]:
            lines.append(("g:price", "%.2f %s" % (info["list_price"], currency)))
            lines.append(("g:sale_price", "%.2f %s" % (info["price"], currency)))
        else:
            lines.append(("g:price", "%.2f %s" % (info["price"], currency)))
        if sku:
            lines.append(("g:mpn", sku))
        barcode = (variant.barcode or "").strip()
        if barcode.isdigit() and len(barcode) in (8, 12, 13, 14):
            lines.append(("g:gtin", barcode))
        elif not sku:
            lines.append(("g:identifier_exists", "no"))
        if variant.weight:
            lines.append(("g:shipping_weight", "%s kg" % round(variant.weight, 3)))
        category = template.public_categ_ids.filtered(
            lambda c: (c.name or "").strip().lower() not in ("all", "shop", "showroom")
        )[:1]
        if category:
            lines.append(("g:product_type", category.name))
        if google_category:
            lines.append(("g:google_product_category", google_category))
        return "<item>\n%s</item>\n" % "".join(
            "<%s>%s</%s>\n" % (tag, escape(str(val)), tag) for tag, val in lines
        )

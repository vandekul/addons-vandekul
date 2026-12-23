# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import time
from xml.sax.saxutils import escape

from odoo import http
from odoo.http import request
from odoo.tools import html2plaintext

DEFAULT_PACKLINK_ZIPS = "CH:3011,GB:SW1A 1AA"
DEFAULT_SHIPPING_COUNTRIES = (
    "BE BR BG CA HR CY CZ DK FI FR DE GR HK IE IT JP LI LT LU SE CH GB US ES"
)


# Shipping tables cache per process: {(db, website, countries): (timestamp, index)}
_SHIPPING_CACHE = {}
_SHIPPING_CACHE_TTL = 3600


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
        shipping = self._shipping_index(icp, currency)
        packlink = self._packlink_context(icp, shipping)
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
                item = self._item(template, variant, base_url, brand, currency, google_category, shipping, packlink)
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

    def _item(self, template, variant, base_url, brand, currency, google_category, shipping,
              packlink):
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
        prices = self._shipping_prices(shipping, variant.weight)
        prices += self._packlink_prices(packlink, variant)
        for country, price in prices:
            lines.append(("g:shipping", None, country, price))
        category = template.public_categ_ids.filtered(
            lambda c: (c.name or "").strip().lower() not in ("all", "shop", "showroom")
        )[:1]
        if category:
            lines.append(("g:product_type", category.name))
        if google_category:
            lines.append(("g:google_product_category", google_category))
        out = []
        for line in lines:
            if line[0] == "g:shipping":
                out.append(
                    "<g:shipping><g:country>%s</g:country><g:service>Standard</g:service>"
                    "<g:price>%.2f %s</g:price></g:shipping>\n" % (line[2], line[3], currency)
                )
            else:
                out.append("<%s>%s</%s>\n" % (line[0], escape(str(line[1])), line[0]))
        return "<item>\n%s</item>\n" % "".join(out)

    def _shipping_index(self, icp, currency):
        """Shipping prices from the published Sendcloud methods, as the checkout quotes them.

        Returns {country code: (tax factor, [(min kg, max kg, price without tax)])}, with
        the price of each weight bracket of the cheapest published method of that country.
        Countries without a published method are left out (no price is invented).
        """
        codes = (icp.get_param("zynthian_seo_jsonld.shipping_countries")
                 or DEFAULT_SHIPPING_COUNTRIES).split()
        cache_key = (request.env.cr.dbname, request.website.id, tuple(codes))
        cached = _SHIPPING_CACHE.get(cache_key)
        if cached and time.time() - cached[0] < _SHIPPING_CACHE_TTL:
            return cached[1]
        env = request.env
        carriers = env["delivery.carrier"].sudo().search([
            ("delivery_type", "=", "sendcloud"), ("active", "=", True),
            ("website_published", "=", True), ("sendcloud_is_return", "=", False),
        ])
        countries = {c.code: c for c in env["res.country"].search([("code", "in", codes)])}
        index = {}
        for code in codes:
            country = countries.get(code)
            if not country:
                continue
            brackets = {}
            for carrier in carriers.filtered(lambda c: country in c.country_ids):
                price, __ = carrier._sendcloud_get_price_per_country(code)
                if price is None:
                    continue
                key = (carrier.sendcloud_min_weight, carrier.sendcloud_max_weight)
                if key not in brackets or price < brackets[key]:
                    brackets[key] = price
            if not brackets:
                continue
            product = carriers[:1].product_id
            partner = env["res.partner"].sudo().new({"country_id": country.id})
            fpos = env["account.fiscal.position"].sudo()._get_fiscal_position(partner)
            taxes = fpos.map_tax(product.taxes_id) if fpos else product.taxes_id
            factor = taxes.compute_all(1000.0, currency=request.website.currency_id,
                                       quantity=1, product=product)["total_included"] / 1000.0
            index[code] = (factor, sorted((lo, hi, p) for (lo, hi), p in brackets.items()))
        _SHIPPING_CACHE[cache_key] = (time.time(), index)
        return index

    def _packlink_context(self, icp, shipping):
        """Countries of the feed without a Sendcloud price that are shipped with Packlink PRO:
        {code: (country, representative postal code, tax factor)} and the carrier."""
        env = request.env
        carrier = env["delivery.carrier"].sudo().search([
            ("delivery_type", "=", "packlink_pro"), ("active", "=", True),
            ("website_published", "=", True),
        ], limit=1)
        if not carrier:
            return None
        wanted = (icp.get_param("zynthian_seo_jsonld.shipping_countries")
                  or DEFAULT_SHIPPING_COUNTRIES).split()
        zips = dict(
            item.split(":", 1)
            for item in (icp.get_param("zynthian_seo_jsonld.packlink_zips")
                         or DEFAULT_PACKLINK_ZIPS).split(",") if ":" in item
        )
        targets = {}
        for code, zip_code in zips.items():
            code = code.strip()
            country = env["res.country"].search([("code", "=", code)], limit=1)
            if code not in wanted or code in shipping or not country or not country.id:
                continue
            product = carrier.product_id
            partner = env["res.partner"].sudo().new({"country_id": country.id})
            fpos = env["account.fiscal.position"].sudo()._get_fiscal_position(partner)
            taxes = fpos.map_tax(product.taxes_id) if fpos else product.taxes_id
            factor = taxes.compute_all(1000.0, currency=request.website.currency_id,
                                       quantity=1, product=product)["total_included"] / 1000.0
            targets[code] = (country, zip_code.strip(), factor)
        return {"carrier": carrier, "targets": targets} if targets else None

    def _packlink_prices(self, ctx, variant):
        """[(country, price with taxes)] quoted by Packlink PRO for one unit of the variant."""
        if not ctx or not variant.weight:
            return []
        result = []
        for code, (country, zip_code, factor) in ctx["targets"].items():
            price = ctx["carrier"]._zyn_packlink_price(variant, country, zip_code)
            if price:
                result.append((code, round(price * factor, 2)))
        return result

    def _shipping_prices(self, index, weight):
        """[(country, price with taxes)] for a weight in kg."""
        if not weight:
            return []
        result = []
        for code, (factor, brackets) in index.items():
            prices = [price for lo, hi, price in brackets if lo <= weight <= hi]
            if prices:
                # cheapest of all the published methods whose weight range holds the weight
                result.append((code, round(min(prices) * factor, 2)))
        return result

# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import json

from markupsafe import Markup

from odoo import models
from odoo.tools import html2plaintext


class ProductTemplate(models.Model):
    _inherit = "product.template"

    def _zyn_jsonld_availability(self, combination_info, variant=None):
        """schema.org availability of a variant (stock data is read from the variant:
        combination_info only carries the free quantity)."""
        variant = (variant or self.product_variant_id).sudo()
        if not variant.is_storable:
            return "https://schema.org/InStock"
        if combination_info.get("free_qty", 0) > 0:
            return "https://schema.org/InStock"
        if variant.allow_out_of_stock_order:
            return "https://schema.org/BackOrder"
        return "https://schema.org/OutOfStock"

    def _zyn_jsonld(self, product_variant, combination_info):
        """Return the JSON-LD (schema.org Product) of the product page as safe markup."""
        self.ensure_one()
        website = self.env["website"].get_current_website()
        base_url = website.get_base_url()
        brand = (
            self.env["ir.config_parameter"].sudo().get_param("zynthian_seo_jsonld.brand")
            or website.name
        )
        variant = product_variant if product_variant else self.product_variant_id
        url = base_url + self.website_url
        data = {
            "@context": "https://schema.org",
            "@type": "Product",
            "name": self.name,
            "url": url,
            "image": [base_url + website.image_url(self, "image_1920")],
            "brand": {"@type": "Brand", "name": brand},
        }
        # the text shown on the page is the eCommerce description (HTML); the sales
        # description is the fallback
        description = html2plaintext(self.description_ecommerce or "").strip()
        description = " ".join(description.split()) or (self.description_sale or "").strip()
        if description:
            data["description"] = description[:5000]
        sku = variant.default_code or self.default_code
        if sku:
            data["sku"] = sku
            data["mpn"] = sku
        barcode = (variant.barcode or "").strip()
        # only a valid GTIN (8, 12, 13 or 14 digits); anything else would be an error in Google
        if barcode.isdigit() and len(barcode) in (8, 12, 13, 14):
            data["gtin"] = barcode
        if not combination_info.get("prevent_zero_price_sale"):
            data["offers"] = {
                "@type": "Offer",
                "url": url,
                "price": "%.2f" % combination_info["price"],
                "priceCurrency": website.currency_id.name,
                "itemCondition": "https://schema.org/NewCondition",
                "availability": self._zyn_jsonld_availability(combination_info, variant),
            }
        out = json.dumps(data, ensure_ascii=False)
        # never let the data close the <script> element
        return Markup(out.replace("<", "\\u003c"))

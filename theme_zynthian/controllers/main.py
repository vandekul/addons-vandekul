# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import http
from odoo.http import request

from ..models.website import ZYN_SHIP_COUNTRY_KEY


class ZynthianBuyBlock(http.Controller):

    @http.route("/theme_zynthian/buy_block_info", type="json", auth="public", website=True)
    def buy_block_info(self, product_template_id):
        """Prices and VAT note of the buy block for the current visitor
        (fiscal position from the customer address or the geolocation)."""
        template = request.env["product.template"].browse(int(product_template_id)).exists()
        if not template or not template.sudo().is_published or not template.sudo().sale_ok:
            return {}
        return request.website._zyn_buy_block_info(template)

    @http.route("/theme_zynthian/ship_country", type="json", auth="public", website=True)
    def ship_country(self, country_id=None):
        """Shipping country chosen on the product page (public visitors): it
        sets the fiscal position, so the prices and the VAT follow it, and an
        open cart is updated with it."""
        if not request.env.user._is_public():
            return {}
        country = request.env["res.country"].sudo().browse(int(country_id or 0)).exists()
        if country:
            request.session[ZYN_SHIP_COUNTRY_KEY] = country.id
        else:
            request.session.pop(ZYN_SHIP_COUNTRY_KEY, None)

        website = request.website
        order = website.sale_get_order()
        if order and order.state == "draft":
            fpos = website._get_current_fiscal_position()
            if order.fiscal_position_id != fpos:
                order.fiscal_position_id = fpos
                order._recompute_taxes()
                order._recompute_prices()
        return {"country_id": country.id}

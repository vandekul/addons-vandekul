# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import http
from odoo.http import request


class ZynthianBuyBlock(http.Controller):

    @http.route("/theme_zynthian/buy_block_info", type="json", auth="public", website=True)
    def buy_block_info(self, product_template_id):
        """Prices and VAT note of the buy block for the current visitor
        (fiscal position from the customer address or the geolocation)."""
        template = request.env["product.template"].browse(int(product_template_id)).exists()
        if not template or not template.sudo().is_published or not template.sudo().sale_ok:
            return {}
        return request.website._zyn_buy_block_info(template)

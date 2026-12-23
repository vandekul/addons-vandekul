# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import logging
import time

from odoo import models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

# {(db, country, package): (expires, price or None)}; quotes are live API calls
_PACKLINK_CACHE = {}
_PACKLINK_TTL = 24 * 3600
_PACKLINK_TTL_FAILED = 3600


class DeliveryCarrier(models.Model):
    _inherit = "delivery.carrier"

    def _zyn_packlink_price(self, variant, country, zip_code):
        """Price (without taxes) that Packlink PRO quotes to ship one unit of the variant
        to a representative postal code of the country, or None.

        A virtual (never saved) sale order is built with the variant and the
        delivery_packlink package rules are reused, so the quote is the one of the
        checkout. Quotes are cached by destination country and package.
        """
        self.ensure_one()
        env = self.env
        partner = env["res.partner"].sudo().new({"country_id": country.id, "zip": zip_code})
        order = env["sale.order"].sudo().new({"partner_shipping_id": partner.id})
        order.order_line = [
            (0, 0, {"product_id": variant.id, "product_uom_qty": 1.0, "order_id": order.id})
        ]
        try:
            package = tuple(self._prepare_order_package(order))
        except AttributeError:  # delivery_packlink is not installed
            return None
        cache_key = (env.cr.dbname, country.code, zip_code, package)
        cached = _PACKLINK_CACHE.get(cache_key)
        if cached and cached[0] > time.time():
            return cached[1]
        price = None
        try:
            service = self._packlink_select_service(order)
            if service:
                price = service["price"]["base_price"] or None
        except UserError as error:
            _logger.warning("Packlink quote for %s %s failed: %s", country.code, package, error)
        ttl = _PACKLINK_TTL if price else _PACKLINK_TTL_FAILED
        _PACKLINK_CACHE[cache_key] = (time.time() + ttl, price)
        return price

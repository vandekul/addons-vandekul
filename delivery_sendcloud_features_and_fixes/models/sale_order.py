# Copyright 2023 Vandekul (<https://github.com/vandekul>)
# License OPL-1 (https://www.odoo.com/documentation/16.0/legal/licenses.html#odoo-apps).

from collections import defaultdict
import logging
import json
import uuid
import pprint

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools.safe_eval import safe_eval

_logger = logging.getLogger(__name__)


class SaleOrder(models.Model):
    _name = "sale.order"
    _inherit = ["sale.order"]

    sendcloud_order_volumetric_weight = fields.Float(compute="_compute_sendcloud_order_volumetric_weight")

    @api.depends(
        "order_line.product_id.weight",
        "order_line.product_id.product_height",
        "order_line.product_id.product_width",
        "order_line.product_id.product_length",
        "order_line.product_qty",
        "order_line.display_type",
    )
    def _compute_sendcloud_order_weight(self):
        # Pes facturable de la comanda: el més gran entre el real i el
        # volumètric. El real d'un KIT és el més gran entre el pes del KIT i
        # la suma dels seus components. L'OCA el fa servir per triar la franja
        # de pes (_is_available_for_order, available_carriers) i com a pes del
        # paquet.
        for order in self:
            lines = order.order_line.filtered(
                lambda ol: not ol.display_type and ol.product_id.type == "consu"
            )
            weight = sum(
                line.product_id._get_sendcloud_real_weight() * line.product_qty
                for line in lines
            )
            weight = self._sendcloud_convert_weight_to_kg(weight)
            order.sendcloud_order_weight = max(weight, order.sendcloud_order_volumetric_weight)

    def _get_delivery_methods(self):
        # El filtre per pes (real o volumètric) ja el fa l'OCA a
        # _is_available_for_order a partir de sendcloud_order_weight
        available_carriers = super()._get_delivery_methods()
        if len(self) != 1:
            return available_carriers

        # Ordenem els mètodes d'enviament del més barat al més car
        def get_dc_price(dc):
            return dc.rate_shipment(self)["price"]

        resultat = available_carriers.sorted(key=get_dc_price)
        # El límit de la integració de Sendcloud només s'aplica als mètodes
        # de Sendcloud (els més barats); els altres es mostren sempre
        sendcloud_carriers = resultat.filtered(lambda c: c.delivery_type == "sendcloud")
        number_of_carriers = sendcloud_carriers.sendcloud_integration_id[:1].number_of_carriers
        if number_of_carriers > 0:
            resultat -= sendcloud_carriers[number_of_carriers:]
        return resultat

    def _cart_update(self, *args, **kwargs):
        """ Override to update carrier quotation if quantity changed """
        # TODO
        # product_id, line_id=None, add_qty=0, set_qty=0
        return super()._cart_update(*args, **kwargs)


    @api.depends(
        "order_line.product_id.product_height",
        "order_line.product_id.product_width",
        "order_line.product_id.product_length",
        "order_line.product_qty",
        "order_line.display_type",
    )
    def _compute_sendcloud_order_volumetric_weight(self):
        for order in self:
            volumetric_weight = sum(
                line.product_id._get_sendcloud_volumetric_weight() * line.product_qty
                for line in order.order_line
                if not line.display_type
                and line.product_id.type == "consu"
                and line.product_id.is_storable
            )
            order.sendcloud_order_volumetric_weight = round(volumetric_weight, 2)

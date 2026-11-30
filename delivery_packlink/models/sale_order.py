# Copyright 2024 Susanna Fort (https://github.com/vandekul)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
from odoo import api, fields, models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    packlink_pro_service_selected = fields.Char(
        string="Packlink PRO service", copy=False
    )
    packlink_pro_service_selected_id = fields.Integer(
        string="Packlink PRO service ID", copy=False
    )
    packlink_pro_customs_required = fields.Boolean(
        string="Customs required", copy=False
    )
    packlink_pro_weight = fields.Float(
        string="Packlink PRO weight",
        compute="_compute_packlink_pro_weight",
        help="Weight used to ask the Packlink PRO rates and to create the "
        "shipment: the greater of the real weight of the products and the "
        "volumetric weight of the package.",
    )
    is_packlink_pro_delivery_type = fields.Boolean(
        compute="_compute_is_packlink_pro_delivery_type", store=True
    )

    @api.depends(
        "carrier_id",
        "order_line.product_id",
        "order_line.product_uom_qty",
    )
    def _compute_packlink_pro_weight(self):
        for order in self:
            carrier = order.carrier_id
            order.packlink_pro_weight = (
                carrier._prepare_order_package(order)[3]
                if carrier.delivery_type == "packlink_pro"
                else 0.0
            )

    @api.depends("carrier_id.delivery_type")
    def _compute_is_packlink_pro_delivery_type(self):
        for order in self:
            order.is_packlink_pro_delivery_type = (
                order.carrier_id.delivery_type == "packlink_pro"
            )

    def set_delivery_line(self, carrier, amount):
        res = super().set_delivery_line(carrier, amount)
        if carrier.delivery_type == "packlink_pro":
            for order in self:
                carrier._packlink_store_service(order)
        return res

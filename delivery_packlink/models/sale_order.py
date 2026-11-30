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
    is_packlink_pro_delivery_type = fields.Boolean(
        compute="_compute_is_packlink_pro_delivery_type", store=True
    )

    @api.depends("carrier_id.delivery_type")
    def _compute_is_packlink_pro_delivery_type(self):
        for order in self:
            order.is_packlink_pro_delivery_type = (
                order.carrier_id.delivery_type == "packlink_pro"
            )

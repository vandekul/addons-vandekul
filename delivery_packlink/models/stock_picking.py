# Copyright 2024 Susanna Fort (https://github.com/vandekul)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
from odoo import fields, models


class StockPicking(models.Model):
    _inherit = "stock.picking"

    packlink_pro_reference = fields.Char(
        string="Packlink PRO reference", copy=False, readonly=True
    )
    packlink_pro_service_selected = fields.Char(
        string="Packlink PRO service", copy=False
    )
    packlink_pro_service_selected_id = fields.Integer(
        string="Packlink PRO service ID", copy=False
    )
    packlink_pro_length = fields.Float(string="Package length", copy=False)
    packlink_pro_height = fields.Float(string="Package height", copy=False)
    packlink_pro_width = fields.Float(string="Package width", copy=False)
    packlink_pro_weight = fields.Float(
        string="Packlink PRO weight",
        copy=False,
        help="Weight sent to Packlink PRO: the greater of the real weight of the "
        "shipped products and the volumetric weight of the package.",
    )
    packlink_pro_customs_required = fields.Boolean(
        string="Customs required", copy=False
    )
    packlink_pro_customs_invoice_id = fields.Char(
        string="Packlink PRO customs invoice ID", copy=False, readonly=True
    )

    def packlink_pro_get_label(self):
        self.ensure_one()
        if self.delivery_type == "packlink_pro":
            self.carrier_id.packlink_pro_get_label(self)

    def packlink_pro_get_customs(self):
        self.ensure_one()
        if self.delivery_type == "packlink_pro":
            self.carrier_id.packlink_pro_get_customs(self)

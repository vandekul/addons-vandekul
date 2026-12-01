# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class ProductTemplateAttributeValue(models.Model):
    _inherit = "product.template.attribute.value"

    zyn_note = fields.Text(
        string="Product Page Note",
        translate=True,
        help="Shown under the options of the product page while this value is "
        "selected, one bullet point per line (e.g. \"Raspberry Pi 5 - 4 GB included\").",
    )


class ProductTemplate(models.Model):
    _inherit = "product.template"

    def _get_combination_info(
        self, combination=False, product_id=False, add_qty=1.0,
        parent_combination=False, only_template=False,
    ):
        info = super()._get_combination_info(
            combination=combination, product_id=product_id, add_qty=add_qty,
            parent_combination=parent_combination, only_template=only_template,
        )
        info["zyn_option_notes"] = self._zyn_option_notes(info.get("combination"))
        return info

    def _zyn_option_notes(self, combination):
        """Notes of the selected values (zyn_note), in the order of the
        attributes of the product: one entry per non-empty line."""
        ptavs = (combination or self.env["product.template.attribute.value"]).sudo()
        ptavs = ptavs.sorted(lambda v: (v.attribute_line_id.sequence, v.attribute_line_id.id))
        notes = []
        for ptav in ptavs:
            notes += [line.strip() for line in (ptav.zyn_note or "").splitlines() if line.strip()]
        return notes

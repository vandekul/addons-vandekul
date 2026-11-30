# Copyright 2026 Vandekul (<https://github.com/vandekul>)

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

# Divisor del pes volumètric per a mides en cm (estàndard de UPS/Sendcloud)
VOLUMETRIC_DIVISOR = 5000
# Límits per avisar de mides poc probables (en cm)
MAX_DIMENSION_CM = 200
MIN_DIMENSION_CM = 0.5
# Avís si el pes volumètric supera aquest múltiple del pes real
VOLUMETRIC_RATIO_WARNING = 20


class ProductProduct(models.Model):
    _inherit = "product.product"

    # ------------------------------------------------------------------ #
    # Pes a partir de la llista de materials                              #
    # ------------------------------------------------------------------ #

    def _get_bom_components_weight(self, bom_type=False, _visited=None):
        """Pes d'una unitat del producte com a suma dels seus components.

        Els components que són KIT es calculen recursivament a partir de la
        seva pròpia llista de materials. Retorna 0 si no hi ha llista.
        """
        self.ensure_one()
        visited = _visited or set()
        if self.id in visited:  # llista de materials circular
            return 0.0
        bom = self.env["mrp.bom"]._bom_find(self, bom_type=bom_type)[self]
        if not bom:
            return 0.0
        bom_qty = bom.product_uom_id._compute_quantity(bom.product_qty, self.uom_id)
        if not bom_qty:
            return 0.0
        weight = 0.0
        for line in bom.bom_line_ids:
            if line._skip_bom_line(self):
                continue
            component = line.product_id
            qty = line.product_uom_id._compute_quantity(line.product_qty, component.uom_id)
            if component.is_kits:
                component_weight = component._get_bom_components_weight(
                    bom_type="phantom", _visited=visited | {self.id}
                )
            else:
                component_weight = component.weight
            weight += component_weight * qty
        return weight / bom_qty

    # ------------------------------------------------------------------ #
    # Mides                                                               #
    # ------------------------------------------------------------------ #

    # Per defecte en cm (product_dimension posa metres): és la unitat del
    # pes volumètric i evita que un "30" es llegeixi com a 30 m
    dimensional_uom_id = fields.Many2one(
        default=lambda self: self.env.ref("uom.product_uom_cm", raise_if_not_found=False)
    )

    def _get_dimensions_cm(self):
        """Llarg, ample i alt en cm, convertits des de la unitat del producte."""
        self.ensure_one()
        dims = (self.product_length, self.product_width, self.product_height)
        uom_cm = self.env.ref("uom.product_uom_cm")
        uom = self.dimensional_uom_id or uom_cm
        return tuple(uom._compute_quantity(d, uom_cm, round=False) for d in dims)

    def _get_sendcloud_volumetric_weight(self):
        """Pes volumètric d'una unitat: llarg x ample x alt (cm) / 5000."""
        self.ensure_one()
        length, width, height = self._get_dimensions_cm()
        if length > 0 and width > 0 and height > 0:
            return length * width * height / VOLUMETRIC_DIVISOR
        return 0.0

    @api.constrains("product_length", "product_width", "product_height", "dimensional_uom_id")
    def _constrains_sendcloud_dimensions(self):
        # Des de la plantilla les mides s'escriuen d'una en una a la variant:
        # allà es comprova quan s'ha desat tot (ProductTemplate.write/create)
        if not self.env.context.get("skip_sendcloud_dimensions_check"):
            self._check_sendcloud_dimensions()

    def _check_sendcloud_dimensions(self):
        for product in self:
            dims = (product.product_length, product.product_width, product.product_height)
            if any(d < 0 for d in dims):
                raise ValidationError(
                    _("The dimensions of %s cannot be negative.") % product.display_name
                )
            if any(dims) and not all(dims):
                raise ValidationError(
                    _(
                        "Fill in the length, width and height of %s, or leave the three "
                        "empty: with only some of them the volumetric weight is not computed."
                    )
                    % product.display_name
                )
            if any(dims) and not product.dimensional_uom_id:
                raise ValidationError(
                    _("Set the dimensional unit of measure of %s.") % product.display_name
                )

    def _get_sendcloud_dimension_warnings(self):
        """Avisos de mides poc probables (no bloquegen el desat)."""
        self.ensure_one()
        dims_cm = self._get_dimensions_cm()
        if not all(d > 0 for d in dims_cm):
            return []
        warnings = []
        uom_name = self.dimensional_uom_id.name or "cm"
        if max(dims_cm) > MAX_DIMENSION_CM:
            warnings.append(
                _("A dimension is longer than %(max)s cm (%(dims)s cm): check the unit of measure (%(uom)s).",
                  max=MAX_DIMENSION_CM, dims=" x ".join("%g" % round(d, 2) for d in dims_cm), uom=uom_name)
            )
        if min(dims_cm) < MIN_DIMENSION_CM:
            warnings.append(
                _("A dimension is shorter than %(min)s cm (%(dims)s cm): check the unit of measure (%(uom)s).",
                  min=MIN_DIMENSION_CM, dims=" x ".join("%g" % round(d, 2) for d in dims_cm), uom=uom_name)
            )
        volumetric = self._get_sendcloud_volumetric_weight()
        if not self.weight:
            warnings.append(_("The product has dimensions but no weight."))
        elif volumetric > VOLUMETRIC_RATIO_WARNING * self.weight and volumetric > 1:
            warnings.append(
                _("The volumetric weight (%(vol)s kg) is more than %(ratio)s times the weight (%(weight)s): "
                  "Sendcloud will charge the volumetric weight. Check the dimensions.",
                  vol=round(volumetric, 2), ratio=VOLUMETRIC_RATIO_WARNING, weight=self.weight)
            )
        return warnings

    @api.onchange("product_length", "product_width", "product_height", "dimensional_uom_id", "weight")
    def _onchange_sendcloud_dimensions(self):
        warnings = self._get_sendcloud_dimension_warnings() if len(self) == 1 else []
        if warnings:
            return {"warning": {"title": _("Check the dimensions"), "message": "\n".join(warnings)}}

    def _get_sendcloud_real_weight(self):
        """Pes real d'una unitat: per a un KIT, el més gran entre el pes del
        KIT i la suma dels seus components."""
        self.ensure_one()
        if self.is_kits:
            return max(self.weight, self._get_bom_components_weight(bom_type="phantom"))
        return self.weight

    def _get_sendcloud_unit_weight(self):
        """Pes facturable d'una unitat: el més gran entre el real i el volumètric."""
        self.ensure_one()
        return max(self._get_sendcloud_real_weight(), self._get_sendcloud_volumetric_weight())

    def action_update_weight_from_bom(self):
        products = self.filtered("bom_ids") | self.filtered(
            lambda p: p.product_tmpl_id.bom_ids.filtered(lambda b: not b.product_id)
        )
        if not products:
            raise UserError(_("The selected products do not have a bill of materials."))
        for product in products:
            weight = product._get_bom_components_weight()
            if weight:
                product.weight = weight
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": _("Weight updated from the bill of materials: %s")
                % ", ".join("%s (%s %s)" % (p.display_name, round(p.weight, 3), p.weight_uom_name) for p in products),
                "next": {"type": "ir.actions.client", "tag": "soft_reload"},
            },
        }


class ProductTemplate(models.Model):
    _inherit = "product.template"

    @api.model_create_multi
    def create(self, vals_list):
        templates = super(
            ProductTemplate, self.with_context(skip_sendcloud_dimensions_check=True)
        ).create(vals_list)
        templates.product_variant_ids._check_sendcloud_dimensions()
        return templates.with_context(self.env.context)

    def write(self, vals):
        res = super(
            ProductTemplate, self.with_context(skip_sendcloud_dimensions_check=True)
        ).write(vals)
        if {"product_length", "product_width", "product_height", "dimensional_uom_id"} & set(vals):
            self.product_variant_ids._check_sendcloud_dimensions()
        return res

    @api.onchange("product_length", "product_width", "product_height", "dimensional_uom_id", "weight")
    def _onchange_sendcloud_dimensions(self):
        # Les mides de la plantilla són les de la seva variant única
        if len(self) != 1 or self.product_variant_count > 1:
            return
        variant = self.product_variant_ids[:1].new(
            {
                "product_length": self.product_length,
                "product_width": self.product_width,
                "product_height": self.product_height,
                "dimensional_uom_id": self.dimensional_uom_id.id,
                "weight": self.weight,
            }
        )
        warnings = variant._get_sendcloud_dimension_warnings()
        if warnings:
            return {"warning": {"title": _("Check the dimensions"), "message": "\n".join(warnings)}}

    def action_update_weight_from_bom(self):
        return self.product_variant_ids.action_update_weight_from_bom()

# Copyright 2023 Vandekul (<https://github.com/vandekul>)
# License OPL-1 (https://www.odoo.com/documentation/16.0/legal/licenses.html#odoo-apps).

import logging
import math
from types import SimpleNamespace

from odoo import _, models
from odoo.exceptions import ValidationError
from odoo.tools import float_round

_logger = logging.getLogger(__name__)

class StockPicking(models.Model):
    _inherit = "stock.picking"

    # ------------------------------------------------------------------ #
    # Pes                                                                 #
    # ------------------------------------------------------------------ #

    def _sendcloud_product_real_weight(self, product):
        """Pes real d'una unitat en kg (per a un KIT, el pes del KIT o la
        suma dels components). És el pes que es declara als elements del
        paquet (duana); el volumètric només compta per al pes del paquet."""
        return self._sendcloud_convert_weight_to_kg(product._get_sendcloud_real_weight())

    def _sendcloud_check_collo_weight(self, weight):
        # El pes de la comanda ja és el facturable (real o volumètric, el més gran)
        order_weight = self.sale_id.sendcloud_order_weight
        if order_weight:
            self.shipping_weight = order_weight
            weight = order_weight
        return super()._sendcloud_check_collo_weight(weight=weight)

    def _prepare_sendcloud_parcels_from_picking(self):
        vals_list = super()._prepare_sendcloud_parcels_from_picking()
        for vals in vals_list:
            self._sendcloud_fit_items_to_parcel_weight(vals)
        return vals_list

    def _sendcloud_fit_items_to_parcel_weight(self, vals):
        """Sendcloud rebutja el paquet si el pes dels elements declarats
        supera el pes del paquet ("parcel_items_weight"). El pes del paquet
        és el facturable (el que paga el client i defineix la franja) i no es
        toca: si per arrodoniments els elements el superen, es treu la
        diferència dels elements més pesants."""
        items = vals.get("parcel_items") or []
        parcel_weight = vals.get("weight") or 0.0
        excess = round(sum(i["weight"] * i["quantity"] for i in items) - parcel_weight, 3)
        if excess <= 0 or not parcel_weight:
            return vals
        _logger.info(
            "SENDCLOUD %s: declared items exceed parcel weight %s by %s kg, adjusted",
            vals.get("order_number"), parcel_weight, excess,
        )
        for item in sorted(items, key=lambda i: i["weight"] * i["quantity"], reverse=True):
            qty = item["quantity"] or 1
            # reducció per unitat arrodonida cap amunt a grams, deixant 1 g
            per_unit = min(math.ceil(round(excess * 1000) / qty) / 1000, item["weight"] - 0.001)
            if per_unit <= 0:
                continue
            item["weight"] = round(item["weight"] - per_unit, 3)
            excess = round(excess - per_unit * qty, 3)
            if excess <= 0:
                break
        return vals

    # ------------------------------------------------------------------ #
    # Elements del paquet (parcel_items)                                  #
    # ------------------------------------------------------------------ #

    def _sendcloud_moves_for_package(self, package=False):
        """Mateixa selecció de moviments que fa l'OCA per a un paquet."""
        move_lines = self.move_ids.mapped("move_line_ids")
        if package:
            move_lines = move_lines.filtered(
                lambda ml: ml.package_id == package or ml.result_package_id == package
            )
        else:
            move_lines = move_lines.filtered(
                lambda ml: not ml.package_id and not ml.result_package_id
            )
        return move_lines.mapped("move_id") if move_lines else self.move_ids

    def _prepare_sendcloud_vals_from_picking(self, package=False):
        vals = super()._prepare_sendcloud_vals_from_picking(package=package)
        if not self.sudo().carrier_id.sendcloud_integration_id.kit_product:
            return vals

        # Un element per línia de venda: els KIT com a producte únic i la
        # resta de productes tal com els prepara l'OCA
        parcel_items = []
        kit_moves_by_line = {}
        for move in self._sendcloud_moves_for_package(package):
            sale_product = move.sale_line_id.product_id
            # is_kits el defineix mrp; sense mrp cap producte es considera kit
            if "is_kits" in sale_product._fields and sale_product.is_kits:
                kit_moves_by_line.setdefault(move.sale_line_id, self.env["stock.move"])
                kit_moves_by_line[move.sale_line_id] |= move
                continue
            line_vals = self._prepare_sendcloud_item_vals_from_moves(move, package=package)
            # l'OCA espera el pes total del moviment i el passa a pes unitari
            line_vals["weight"] = (
                line_vals["weight"] / line_vals["quantity"] if line_vals["quantity"] else 0.0
            )
            parcel_items.append(line_vals)
        for sale_line, moves in kit_moves_by_line.items():
            parcel_items.append(self._prepare_sendcloud_item_vals_from_kit(sale_line, moves))
        vals["parcel_items"] = parcel_items
        return vals

    def _prepare_sendcloud_item_vals_from_moves(self, move, package=False):
        line_vals = super()._prepare_sendcloud_item_vals_from_moves(move=move, package=package)
        # Pes total del moviment (l'OCA el divideix per la quantitat)
        weight = self._sendcloud_convert_weight_to_kg(move.product_id.weight) * line_vals["quantity"]

        # Preu del component d'un KIT: part proporcional al cost dins del KIT
        sale_line = move.sale_line_id
        price_unit = self._sendcloud_sale_line_unit_value(sale_line)
        if sale_line.product_id != move.product_id and sale_line.purchase_price:
            price = (move.product_id.standard_price / sale_line.purchase_price) * price_unit
        else:
            price = price_unit

        line_vals.update(
            {
                "weight": weight,
                "description": move.product_id.display_name,
                "value": float_round(price, precision_digits=2),
            }
        )
        return line_vals

    def _sendcloud_sale_line_unit_value(self, sale_line):
        """Preu unitari sense impostos i amb descompte de la línia de venda."""
        if sale_line.product_uom_qty:
            return sale_line.price_subtotal / sale_line.product_uom_qty
        return sale_line.price_unit

    def _prepare_sendcloud_item_vals_from_kit(self, sale_line, moves):
        """Element únic per a un KIT a partir de la seva línia de venda."""
        kit = sale_line.product_id
        quantity = int(sale_line.product_uom_qty)
        weight = self._sendcloud_product_real_weight(kit)
        price = float_round(self._sendcloud_sale_line_unit_value(sale_line), precision_digits=2)

        # Parcel items (mandatory); weight i value són per unitat
        line_vals = {
            "description": kit.display_name,
            "quantity": quantity,
            "weight": weight,
            "value": price,
            # not converted to euro as the currency is always set
        }
        _logger.info(
            "SENDCLOUD KIT ITEM: %s - qty %s - weight %s - value %s",
            kit.display_name, quantity, weight, price,
        )

        # Parcel items (mandatory when shipping outside of EU): el codi HS i
        # el país d'origen són els del producte KIT, no els dels components
        partner = self.partner_id
        is_outside_eu = not partner.sendcloud_is_in_eu
        state_requires_hs_code = self._check_state_requires_hs_code(
            partner.country_id.code, partner.state_id.code
        )
        if is_outside_eu or state_requires_hs_code:
            customs = self._prepare_sendcloud_parcel_items_outside_eu(
                SimpleNamespace(product_tmpl_id=kit.product_tmpl_id)
            )
            if not customs.get("hs_code"):
                raise ValidationError(
                    _(
                        "Harmonized System Code is mandatory when shipping outside of EU and to some states.\n"
                        "You should set the HS Code for product %s"
                    )
                    % kit.product_tmpl_id.name
                )
            if not customs.get("origin_country"):
                raise ValidationError(
                    _("Origin Country is mandatory when shipping outside of EU and to some states.")
                )
            line_vals.update(customs)

        # Parcel items (optional)
        if kit.default_code:
            line_vals["sku"] = kit.default_code
        line_vals.update({"product_id": "", "properties": {}})
        return line_vals

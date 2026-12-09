# Copyright 2024 Susanna Fort (https://github.com/vandekul)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
import base64
import logging
import re

from markupsafe import Markup

from odoo import _, fields, models
from odoo.exceptions import UserError

from .packlink_pro_request import PacklinkProRequest

_logger = logging.getLogger(__name__)

# Packlink only returns the carrier's generic tracking page: build a direct link
# with the tracking number for the most common carriers.
# States of a Packlink PRO shipment that has not been paid yet
PACKLINK_DRAFT_STATES = ("AWAITING_COMPLETION", "READY_TO_PURCHASE")

PACKLINK_TRACKING_URLS = {
    "fedex": "https://www.fedex.com/fedextrack/?trknbr={}",
    "ups": "https://www.ups.com/track?tracknum={}",
    "dhl": "https://www.dhl.com/es-es/home/tracking/tracking-express.html"
    "?tracking-id={}",
    "tnt": "https://www.tnt.com/express/es_es/site/shipping-tools/tracking.html"
    "?searchType=con&cons={}",
    "gls": "https://gls-group.com/ES/es/seguimiento-envio/?match={}",
    "seur": "https://www.seur.com/livetracking/?segOnlineIdentificador={}",
    "correos": "https://www.correos.es/es/es/herramientas/localizador/envios/detalle"
    "?tracking-number={}",
}

# Customs mention of the items given for free (warranty replacements...)
NO_COMMERCIAL_VALUE = "No commercial value"

# Packlink only knows postal codes written in the official format of each
# country and returns no service at all otherwise (e.g. "93195" instead of
# "931 95" for Sweden). Rules applied to the code without spaces nor hyphens.
PACKLINK_ZIP_PREFIXES = {"LV": "LV", "LT": "LT", "LU": "L"}
PACKLINK_ZIP_FORMATS = {
    "SE": (r"^(\d{3})(\d{2})$", r"\1 \2"),
    "GR": (r"^(\d{3})(\d{2})$", r"\1 \2"),
    "CZ": (r"^(\d{3})(\d{2})$", r"\1 \2"),
    "SK": (r"^(\d{3})(\d{2})$", r"\1 \2"),
    "PL": (r"^(\d{2})(\d{3})$", r"\1-\2"),
    "PT": (r"^(\d{4})(\d{3})$", r"\1-\2"),
    "NL": (r"^(\d{4})([A-Z]{2})$", r"\1 \2"),
    "GB": (r"^([A-Z0-9]{2,4})(\d[A-Z]{2})$", r"\1 \2"),
    "IE": (r"^([A-Z0-9]{3})([A-Z0-9]{4})$", r"\1 \2"),
    "MT": (r"^([A-Z]{3})(\d{4})$", r"\1 \2"),
    "CA": (r"^([A-Z]\d[A-Z])(\d[A-Z]\d)$", r"\1 \2"),
    "JP": (r"^(\d{3})(\d{4})$", r"\1-\2"),
    "BR": (r"^(\d{5})(\d{3})$", r"\1-\2"),
}


def packlink_format_zip(country_code, zip_code):
    """Return the postal code in the format Packlink expects for the country."""
    zip_code = (zip_code or "").strip()
    if not zip_code or not country_code:
        return zip_code
    compact = re.sub(r"[\s-]", "", zip_code.upper())
    prefix = PACKLINK_ZIP_PREFIXES.get(country_code)
    if prefix and compact.startswith(prefix) and compact[len(prefix) :].isdigit():
        return compact[len(prefix) :]
    rule = PACKLINK_ZIP_FORMATS.get(country_code)
    if rule and re.match(rule[0], compact):
        return re.sub(rule[0], rule[1], compact)
    return zip_code


class DeliveryCarrier(models.Model):
    _inherit = "delivery.carrier"

    delivery_type = fields.Selection(
        selection_add=[("packlink_pro", "Packlink PRO")],
        ondelete={"packlink_pro": "set default"},
    )
    packlink_pro_api = fields.Char(string="Packlink PRO API key")
    packlink_pro_draft = fields.Boolean(
        string="Create as draft",
        default=True,
        help="Create the shipment as a draft in Packlink PRO, so it can be "
        "reviewed and paid there. Otherwise an order is created directly.",
    )
    packlink_pro_sender_id = fields.Many2one(
        comodel_name="res.partner",
        string="Sender contact",
        help="Contact whose name is sent as the shipment sender. When empty, the "
        "company is used. The address is taken from this contact if it has one, "
        "otherwise from the company.",
    )
    packlink_pro_content = fields.Char(
        string="Shipment content",
        help="Description of the shipment content. When empty, the names of the "
        "shipped products are used.",
    )
    packlink_pro_dropoff = fields.Boolean(
        string="Drop-off at origin",
        help="Only use services where the parcel is dropped off at a point.",
    )
    packlink_pro_delivery_to_parcelshop = fields.Boolean(
        string="Delivery to parcel shop",
        help="Only use services that deliver to a parcel shop.",
    )
    # Package dimensions (cm)
    packlink_pro_kit_length = fields.Float(string="Kit box length", default=30.0)
    packlink_pro_kit_height = fields.Float(string="Kit box height", default=27.0)
    packlink_pro_kit_width = fields.Float(string="Kit box width", default=14.0)
    packlink_pro_envelope_length = fields.Float(string="Envelope length", default=27.0)
    packlink_pro_envelope_height = fields.Float(string="Envelope height", default=24.0)
    packlink_pro_envelope_width = fields.Float(string="Envelope width", default=3.0)
    packlink_pro_accessories_height = fields.Float(
        string="Accessories box height",
        default=5.0,
        help="Height added to stacked packages for the products without height.",
    )
    packlink_pro_volumetric_coefficient = fields.Float(
        string="Volumetric coefficient",
        default=5000,
        help="Volumetric weight = length x height x width / coefficient.",
    )
    # Customs (shipments outside a customs union, e.g. ES -> US)
    packlink_pro_customs_reason = fields.Selection(
        selection=[
            ("purchase_or_sale", "Purchase or sale"),
            ("personal_belongings", "Personal belongings"),
            ("sample", "Sample"),
            ("documents", "Documents"),
            ("return", "Return"),
        ],
        string="Reason for export",
        default="purchase_or_sale",
    )
    packlink_pro_customs_sender_type = fields.Selection(
        selection=[("company", "Company"), ("private_person", "Private person")],
        string="Customs sender type",
        default="company",
    )
    packlink_pro_customs_receiver_type = fields.Selection(
        selection=[("private_person", "Private person"), ("company", "Company")],
        string="Default customs receiver type",
        default="private_person",
        help="Receivers that are companies are always declared as companies.",
    )
    packlink_pro_customs_eori = fields.Char(
        string="EORI number",
        help="When empty, the company VAT number is used.",
    )
    packlink_pro_customs_tariff = fields.Char(
        string="Default HS code",
        help="Used for the products without HS code.",
    )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _packlink_split_name(full_name):
        """Packlink requires name and surname: a one-word name is used for both."""
        full_name = (full_name or "").strip()
        parts = full_name.split(None, 1)
        if len(parts) == 2:
            return parts[0], parts[1]
        return full_name, full_name

    @staticmethod
    def _packlink_is_kit(product):
        """`is_kits` is defined by mrp: without mrp no product is a kit."""
        return "is_kits" in product._fields and product.is_kits

    def _packlink_get_order(self, picking):
        return picking.sale_id or self.env["sale.order"].search(
            [("name", "=", picking.origin)], limit=1
        )

    def _packlink_shipping_lines(self, order):
        """Physical order lines to ship.

        The package is built from the sale order lines and not from the stock
        moves, so a kit is shipped (and declared at customs) as the kit product
        and never as its components.
        """
        return order.order_line.filtered(
            lambda line: not line.is_delivery
            and not line.display_type
            and line.product_id.type == "consu"
            and line.product_uom_qty > 0
        )

    def _packlink_sender(self):
        """Return (contact, address partner) used as the shipment sender."""
        company_partner = self.env.company.partner_id
        contact = self.packlink_pro_sender_id or company_partner
        address = contact if contact.street else company_partner
        return contact, address

    def _packlink_content(self, order):
        if self.packlink_pro_content:
            return self.packlink_pro_content
        names = self._packlink_shipping_lines(order).mapped("product_id.name")
        return ", ".join(names)[:255] or order.name

    # ------------------------------------------------------------------
    # Package
    # ------------------------------------------------------------------

    def _get_order_type(self, order):
        """Package type of the order: kit, stacked or envelope."""
        order_type = "envelope"
        for line in self._packlink_shipping_lines(order):
            if self._packlink_is_kit(line.product_id):
                return "kit"
            if line.product_id.product_height:
                order_type = "stacked"
        return order_type

    def _prepare_order_package(self, order):
        """Return (length, height, width, weight) of the order package.

        The same values are used to ask the rates and to create the shipment.
        The weight is the real weight of the shipped products (a kit counts
        with the weight of the kit product, not of its components) or the
        volumetric weight of the package, whichever is greater.
        """
        lines = self._packlink_shipping_lines(order)
        order_type = self._get_order_type(order)
        real_weight = sum(
            line.product_id.weight * line.product_uom_qty for line in lines
        )
        if order_type == "kit":
            # Kit boxes are stacked: one box height per kit unit
            kits = sum(
                line.product_uom_qty
                for line in lines
                if self._packlink_is_kit(line.product_id)
            )
            length = self.packlink_pro_kit_length
            width = self.packlink_pro_kit_width
            height = self.packlink_pro_kit_height * max(kits, 1)
        elif order_type == "stacked":
            length = self.packlink_pro_kit_length
            width = self.packlink_pro_kit_width
            height = 0.0
            accessories = False
            for line in lines:
                product = line.product_id
                if product.product_height:
                    height += product.product_height * line.product_uom_qty
                elif not accessories:
                    height += self.packlink_pro_accessories_height
                    accessories = True
        else:
            length = self.packlink_pro_envelope_length
            height = self.packlink_pro_envelope_height
            width = self.packlink_pro_envelope_width
        coefficient = self.packlink_pro_volumetric_coefficient or 5000
        volumetric_weight = (length * height * width) / coefficient
        weight = round(max(real_weight, volumetric_weight), 3)
        _logger.debug(
            "Packlink PRO %s package %sx%sx%s: real %s kg, volumetric %s kg",
            order_type,
            length,
            height,
            width,
            real_weight,
            volumetric_weight,
        )
        return (length, height, width, weight)

    # ------------------------------------------------------------------
    # Requests values
    # ------------------------------------------------------------------

    def _packlink_zip(self, partner):
        return packlink_format_zip(partner.country_id.code, partner.zip)

    def _prepare_packlink_pro_order(self, order):
        length, height, width, weight = self._prepare_order_package(order)
        company = self.env.company
        return {
            "from": {
                "country": company.country_id.code,
                "zip": self._packlink_zip(company),
            },
            "packages": [
                {"length": length, "height": height, "width": width, "weight": weight}
            ],
            "to": {
                "country": order.partner_shipping_id.country_id.code,
                "zip": self._packlink_zip(order.partner_shipping_id),
            },
        }

    def _prepare_vals_create_draft(self, order, picking, weight):
        company = self.env.company
        contact, address = self._packlink_sender()
        sender_name, sender_surname = self._packlink_split_name(contact.name)
        partner = picking.partner_id
        name, surname = self._packlink_split_name(partner.name)
        return {
            "from": {
                "name": sender_name,
                "surname": sender_surname,
                "company": company.name,
                "phone": contact.phone or address.phone or company.phone,
                "email": contact.email or address.email or company.email,
                "street1": address.street,
                "city": address.city,
                "zip_code": self._packlink_zip(address),
                "country": address.country_id.code,
                "state": address.state_id.code,
            },
            "content": self._packlink_content(order),
            "contentvalue": self._packlink_content_value(order),
            "service_id": order.packlink_pro_service_selected_id,
            "source": order.name,
            "packages": [
                {
                    "height": picking.packlink_pro_height,
                    "length": picking.packlink_pro_length,
                    "width": picking.packlink_pro_width,
                    "weight": weight,
                }
            ],
            "to": {
                "name": name,
                "surname": surname,
                "phone": partner.phone or partner.mobile,
                "email": partner.email,
                "street1": partner.street,
                "city": partner.city,
                "zip_code": self._packlink_zip(partner),
                "state": partner.state_id.code,
                "country": partner.country_id.code,
            },
        }

    # ------------------------------------------------------------------
    # Customs
    # ------------------------------------------------------------------

    def _packlink_needs_customs(self, request, picking):
        """Customs are needed when the service requires them or when origin and
        destination share no customs union."""
        partner = picking.partner_id
        company = self.env.company
        if not partner.country_id or partner.country_id == company.country_id:
            return False
        if picking.packlink_pro_customs_required:
            return True
        return request.is_international(
            company.country_id.code,
            self._packlink_zip(company),
            partner.country_id.code,
            self._packlink_zip(partner),
        )

    @staticmethod
    def _packlink_reward(line):
        """Loyalty reward (promotion, coupon) of a line, if sale_loyalty is
        installed."""
        return line.reward_id if "reward_id" in line._fields else None

    def _packlink_discount_lines(self, order):
        """Negative order lines that discount the goods (promotions, coupons,
        global discounts), not the shipping."""
        return order.order_line.filtered(
            lambda line: not line.is_delivery
            and not line.display_type
            and line.price_subtotal < 0
            and not (
                self._packlink_reward(line)
                and self._packlink_reward(line).reward_type == "shipping"
            )
        )

    def _packlink_line_values(self, order):
        """Declared value (tax excluded) of each shipped line.

        A kit is a single line with the kit price. Line discounts are already
        in the subtotal; discount lines (promotions, coupons) are spread over
        the products they apply to, in proportion to their value.
        """
        lines = self._packlink_shipping_lines(order)
        values = {line: line.price_subtotal for line in lines}
        for discount in self._packlink_discount_lines(order):
            targets = lines
            reward = self._packlink_reward(discount)
            if reward and reward.discount_applicability == "specific":
                products = lines.product_id.filtered_domain(
                    reward._get_discount_product_domain()
                )
                targets = (
                    lines.filtered_domain([("product_id", "in", products.ids)]) or lines
                )
            base = sum(values[line] for line in targets)
            if base <= 0:
                continue
            shares = {line: values[line] / base for line in targets}
            for line in targets:
                values[line] += discount.price_subtotal * shares[line]
        return {line: max(value, 0.0) for line, value in values.items()}

    def _packlink_content_value(self, order):
        """Value of the shipped goods, without shipping and after discounts."""
        return round(sum(self._packlink_line_values(order).values()), 2)

    def _packlink_shipping_cost(self, order):
        """Shipping charged to the customer, after shipping discounts."""
        lines = order.order_line.filtered(
            lambda line: line.is_delivery
            or (
                self._packlink_reward(line)
                and self._packlink_reward(line).reward_type == "shipping"
            )
        )
        return round(max(sum(lines.mapped("price_subtotal")), 0.0), 2)

    def _packlink_free_item_value(self, order, line):
        """Unit value declared for a free item: its price on the order or, if
        it has none, its sales price."""
        if line.price_unit > 0:
            return round(line.price_unit, 2)
        product = line.product_id
        return round(
            product.currency_id._convert(
                product.lst_price,
                order.currency_id,
                order.company_id,
                order.date_order or fields.Date.today(),
            ),
            2,
        )

    def _packlink_customs_items(self, order, weight):
        """One inventory line per shipped order line (a kit is a single line)."""
        items = []
        line_values = self._packlink_line_values(order)
        for line, line_value in line_values.items():
            product = line.product_id
            description = product.name or line.name or ""
            unit_value = round(line_value / line.product_uom_qty, 2)
            if not unit_value:
                # Free item (e.g. warranty replacement): customs need a value,
                # so declare the sale price and mark it with no commercial value
                unit_value = self._packlink_free_item_value(order, line)
                description = f"{description[:232]} - {NO_COMMERCIAL_VALUE}"
            items.append(
                {
                    "tariff_number": product.hs_code
                    or self.packlink_pro_customs_tariff
                    or "",
                    "description": description[:255],
                    "country_of_origin": product.country_of_origin.code
                    or self.env.company.country_id.code,
                    "item_value": {
                        "currency": order.currency_id.name,
                        "value": unit_value,
                    },
                    "item_weight": product.weight or 0.0,
                    "quantity": int(line.product_uom_qty),
                }
            )
        # Share the package weight among the items without weight
        known = sum(i["item_weight"] * i["quantity"] for i in items)
        no_weight = [i for i in items if not i["item_weight"]]
        units = sum(i["quantity"] for i in no_weight)
        if units:
            each = max((weight - known) / units, 0.01)
            for item in no_weight:
                item["item_weight"] = round(each, 2)
        return items

    def _prepare_customs_invoice_vals(self, order, picking, weight):
        company = self.env.company
        contact, address = self._packlink_sender()
        partner = picking.partner_id
        is_company_sender = self.packlink_pro_customs_sender_type == "company"
        receiver_type = (
            "company"
            if partner.commercial_partner_id.is_company
            else self.packlink_pro_customs_receiver_type
        )
        items = self._packlink_customs_items(order, weight)
        if not items:
            raise UserError(
                _("Order %s has no physical product to declare at customs.")
                % order.name
            )
        invoices = order.invoice_ids.filtered(
            lambda inv: inv.state == "posted" and inv.move_type == "out_invoice"
        )
        vat = company.vat or ""
        return {
            "invoice_number": invoices[:1].name or order.name,
            "sender": {
                "user_type": self.packlink_pro_customs_sender_type,
                "full_name": contact.name,
                "tax_id": "" if is_company_sender else vat,
                "company_name": company.name if is_company_sender else "",
                "vat_number": vat if is_company_sender else "",
                "eori_number": (self.packlink_pro_customs_eori or vat)
                if is_company_sender
                else "",
                "address": " ".join(filter(None, [address.street, address.street2])),
                "postal_code": self._packlink_zip(address),
                "city": address.city,
                "country": address.country_id.code,
                "phone_number": contact.phone or address.phone or company.phone,
            },
            "receiver": {
                "user_type": receiver_type,
                "full_name": partner.name,
                "tax_id": (partner.vat or "")
                if receiver_type == "private_person"
                else "",
                "company_name": (partner.commercial_company_name or partner.name)
                if receiver_type == "company"
                else "",
                "vat_number": (partner.vat or "") if receiver_type == "company" else "",
                "eori_number": "",
                "address": " ".join(filter(None, [partner.street, partner.street2])),
                "postal_code": self._packlink_zip(partner),
                "city": partner.city,
                "country": partner.country_id.code,
                "phone_number": partner.phone or partner.mobile or "",
            },
            "inventory_of_contents": items,
            "reason_for_export": self.packlink_pro_customs_reason or "purchase_or_sale",
            "shipment_details": {
                "parcels_size": 1,
                "parcels_weight": round(weight, 2),
                # Transport cost ("Shipping cost" in the PDF), not the goods value
                "cost": {
                    "currency": order.currency_id.name,
                    "value": self._packlink_shipping_cost(order),
                },
            },
            "signature": {"full_name": contact.name, "city": address.city},
        }

    # ------------------------------------------------------------------
    # delivery.carrier API
    # ------------------------------------------------------------------

    def _packlink_select_service(self, order):
        """Return the cheapest Packlink PRO service matching the carrier options,
        or None when there is none."""
        services = PacklinkProRequest(self).get_services(
            self._prepare_packlink_pro_order(order)
        )
        best = None
        for service in services:
            try:
                price = service["price"]["base_price"]
                if (
                    price
                    and self.packlink_pro_dropoff == service["dropoff"]
                    and self.packlink_pro_delivery_to_parcelshop
                    == service["delivery_to_parcelshop"]
                    and (best is None or price < best["price"]["base_price"])
                ):
                    best = service
            except (KeyError, TypeError):
                _logger.debug("Packlink PRO: skipping service %s", service)
        return best

    def _packlink_store_service(self, order):
        """Save on the order the service that will be used for the shipment."""
        try:
            service = self._packlink_select_service(order)
        except UserError as error:
            _logger.warning(
                "Packlink PRO: no service saved on order %s: %s", order.name, error
            )
            service = None
        service = service or {}
        order.write(
            {
                "packlink_pro_service_selected": service.get("carrier_name", False),
                "packlink_pro_service_selected_id": service.get("id", 0),
                "packlink_pro_customs_required": bool(service.get("customs_required")),
            }
        )
        return service

    def packlink_pro_rate_shipment(self, order):
        # Do not write on the order here: the website checkout asks the rate of
        # every delivery method in parallel requests, and writing the same order
        # from all of them raises concurrent update errors. The service is saved
        # when the delivery method is set (see sale.order.set_delivery_line).
        service = self._packlink_select_service(order)
        price = service["price"]["base_price"] if service else 0.0
        if not price:
            return {
                "success": False,
                "price": 0.0,
                "error_message": _(
                    "No Packlink PRO service is available for this destination "
                    "(%(country)s, postal code %(zip)s). Check that the postal code "
                    "exists and is correct."
                )
                % {
                    "country": order.partner_shipping_id.country_id.name or "-",
                    "zip": self._packlink_zip(order.partner_shipping_id) or "-",
                },
                "warning_message": False,
            }
        return {
            "success": True,
            "price": price,
            "error_message": False,
            "warning_message": False,
        }

    def _packlink_send_picking(self, request, picking, draft):
        """Create the Packlink PRO shipment of a delivery order.

        :param bool draft: create a draft to be paid in Packlink PRO instead of
            a paid order
        :return: (shipment reference, price)
        """
        # The package is built from the sale order (see _packlink_shipping_lines)
        order = self._packlink_get_order(picking)
        if not order:
            raise UserError(
                _("Delivery order %s has no sale order to ship.") % picking.name
            )
        if not order.packlink_pro_service_selected_id:
            self._packlink_store_service(order)
        length, height, width, weight = self._prepare_order_package(order)
        picking.write(
            {
                "packlink_pro_length": length,
                "packlink_pro_height": height,
                "packlink_pro_width": width,
                "packlink_pro_weight": weight,
                "packlink_pro_customs_required": order.packlink_pro_customs_required,
                "packlink_pro_customs_invoice_id": False,
                "packlink_pro_service_selected": order.packlink_pro_service_selected,
                "packlink_pro_service_selected_id": (
                    order.packlink_pro_service_selected_id
                ),
            }
        )
        vals = self._prepare_vals_create_draft(order, picking, weight)
        if self._packlink_needs_customs(request, picking):
            customs_vals = self._prepare_customs_invoice_vals(order, picking, weight)
            picking.write(
                {
                    "packlink_pro_customs_required": True,
                    "packlink_pro_customs_invoice_id": request.post_customs_invoice(
                        customs_vals
                    ),
                }
            )
            vals["has_customs"] = True
            vals["customs"] = {
                "customs_invoice_id": picking.packlink_pro_customs_invoice_id
            }
        if draft:
            result = request.post_create_draft(vals)
            reference = result["reference"]
            details = request.get_shipment_details(reference)
            price = (details.get("price") or {}).get("base_price")
        else:
            result = request.post_create_order({"shipments": [vals]})
            shipment = result["shipments"][0]
            reference = shipment["shipment_reference"]
            price = shipment.get("total_price")
        picking.packlink_pro_reference = reference
        return reference, price or 0.0

    def packlink_pro_send_shipping(self, pickings):
        res = []
        request = PacklinkProRequest(self)
        for picking in pickings.filtered(lambda p: p.picking_type_code == "outgoing"):
            reference, price = self._packlink_send_picking(
                request, picking, self.packlink_pro_draft
            )
            res.append({"exact_price": price, "tracking_number": reference})
        return res

    def _packlink_picking_summary(self, picking):
        """Packlink PRO data of a delivery order, to keep it in the chatter."""
        fields_list = [
            "carrier_tracking_ref",
            "packlink_pro_reference",
            "packlink_pro_service_selected",
            "packlink_pro_service_selected_id",
            "packlink_pro_length",
            "packlink_pro_height",
            "packlink_pro_width",
            "packlink_pro_weight",
            "carrier_price",
            "packlink_pro_customs_required",
            "packlink_pro_customs_invoice_id",
        ]
        return [
            (picking._fields[name].get_description(self.env)["string"], picking[name])
            for name in fields_list
        ]

    @staticmethod
    def _packlink_display(value):
        if isinstance(value, bool) and not value:
            return "-"
        return value

    def packlink_pro_new_draft(self, picking):
        """Create a new Packlink PRO draft for a delivery order from its current
        data. The previous data is kept in the chatter and the delivery order
        keeps the new shipment."""
        previous = self._packlink_picking_summary(picking)
        _logger.info(
            "Packlink PRO: new draft for %s, previous data: %s", picking.name, previous
        )
        order = self._packlink_get_order(picking)
        # The service saved on the order may no longer be offered
        service = self._packlink_store_service(order) if order else {}
        # Documents of the previous shipment must not be used for the new one
        removed = self._packlink_remove_documents(picking)
        request = PacklinkProRequest(self)
        reference, price = self._packlink_send_picking(request, picking, draft=True)
        # Packlink PRO prices a draft only once it is completed: use the quote
        price = price or (service.get("price") or {}).get("base_price") or 0.0
        picking.write({"carrier_tracking_ref": reference, "carrier_price": price})
        current = self._packlink_picking_summary(picking)
        _logger.info(
            "Packlink PRO: new draft %s for %s, data: %s",
            reference,
            picking.name,
            current,
        )
        rows = Markup("").join(
            Markup("<li>%s: %s &rarr; %s</li>")
            % (label, self._packlink_display(old), self._packlink_display(new))
            for (label, old), (_label, new) in zip(previous, current, strict=True)
        )
        picking.message_post(
            body=Markup("<p>%s</p><ul>%s</ul>%s")
            % (
                _("New Packlink PRO draft %s created. Previous and new data:")
                % reference,
                rows,
                self._packlink_removed_documents_note(removed),
            )
        )
        return reference

    def _packlink_remove_documents(self, picking):
        """Delete the Packlink PRO labels and customs invoices downloaded on a
        delivery order and return their names."""
        attachments = self.env["ir.attachment"].search(
            [
                ("res_model", "=", picking._name),
                ("res_id", "=", picking.id),
                "|",
                ("name", "=like", "label-%.pdf"),
                ("name", "=like", "customs-%.pdf"),
            ]
        )
        names = attachments.mapped("name")
        if attachments:
            _logger.info(
                "Packlink PRO: documents removed from %s: %s", picking.name, names
            )
            attachments.unlink()
        return names

    @staticmethod
    def _packlink_removed_documents_note(names):
        if not names:
            return Markup("")
        return Markup("<p>%s</p>") % (_("Documents removed: %s") % ", ".join(names))

    def packlink_pro_delete_draft(self, picking):
        """Delete the Packlink PRO draft of a delivery order together with its
        Packlink PRO data and downloaded documents."""
        reference = (
            picking.carrier_tracking_ref or picking.packlink_pro_reference or ""
        ).strip()
        if not reference:
            raise UserError(
                _("Delivery order %s has no Packlink PRO shipment.") % picking.name
            )
        request = PacklinkProRequest(self)
        details = request.get_shipment_details(reference, missing_ok=True)
        state = details and details.get("state")
        if details is not None and state not in PACKLINK_DRAFT_STATES:
            raise UserError(
                _(
                    "Packlink PRO shipment %(reference)s is not a draft (status "
                    "%(state)s) and cannot be deleted from Odoo."
                )
                % {"reference": reference, "state": state or "-"}
            )
        previous = self._packlink_picking_summary(picking)
        _logger.info(
            "Packlink PRO: deleting draft %s of %s, previous data: %s",
            reference,
            picking.name,
            previous,
        )
        if details is None:
            message = _(
                "Packlink PRO shipment %s no longer exists in Packlink PRO. Its "
                "data was removed. Previous data:"
            )
        else:
            request.delete_shipment(reference)
            message = _("Packlink PRO draft %s deleted. Previous data:")
        removed = self._packlink_remove_documents(picking)
        picking.write(
            {
                "carrier_tracking_ref": False,
                "packlink_pro_reference": False,
                "packlink_pro_service_selected": False,
                "packlink_pro_service_selected_id": 0,
                "packlink_pro_length": 0.0,
                "packlink_pro_height": 0.0,
                "packlink_pro_width": 0.0,
                "packlink_pro_weight": 0.0,
                "carrier_price": 0.0,
                "packlink_pro_customs_required": False,
                "packlink_pro_customs_invoice_id": False,
            }
        )
        rows = Markup("").join(
            Markup("<li>%s: %s</li>") % (label, self._packlink_display(old))
            for label, old in previous
        )
        picking.message_post(
            body=Markup("<p>%s</p><ul>%s</ul>%s")
            % (
                message % reference,
                rows,
                self._packlink_removed_documents_note(removed),
            )
        )
        return reference

    def packlink_pro_get_tracking_link(self, picking):
        details = PacklinkProRequest(self).get_shipment_details(
            picking.packlink_pro_reference or picking.carrier_tracking_ref
        )
        trackings = details.get("trackings") or []
        carrier = (details.get("carrier") or "").lower()
        if trackings:
            for key, url in PACKLINK_TRACKING_URLS.items():
                if key in carrier:
                    return url.format(trackings[0])
        return details.get("tracking_url")

    def _packlink_picking_vals_from_details(self, details):
        """Delivery order values from the Packlink PRO shipment details."""
        packages = details.get("packages") or [{}]
        service_info = details.get("service_info") or {}
        carrier_name = details.get("carrier") or service_info.get("carrier_name")
        service_name = details.get("service") or service_info.get("name")
        service_id = details.get("service_id") or service_info.get("id")
        price = (details.get("price") or {}).get("base_price")
        vals = {
            "carrier_id": self.id,
            "packlink_pro_reference": details.get("packlink_reference"),
            "packlink_pro_service_selected": " ".join(
                filter(None, [carrier_name, service_name])
            ),
            "packlink_pro_service_selected_id": int(service_id)
            if str(service_id or "").isdigit()
            else 0,
            "packlink_pro_length": packages[0].get("length") or 0.0,
            "packlink_pro_height": packages[0].get("height") or 0.0,
            "packlink_pro_width": packages[0].get("width") or 0.0,
            "packlink_pro_weight": sum(p.get("weight") or 0.0 for p in packages),
            "packlink_pro_customs_required": bool(details.get("has_customs")),
            "packlink_pro_customs_invoice_id": (details.get("customs") or {}).get(
                "customs_invoice_id"
            )
            or False,
        }
        if price is not None:
            vals["carrier_price"] = price
        return vals

    def packlink_pro_update_picking(self, picking):
        """Rewrite the Packlink PRO data of a delivery order from the shipment
        whose reference is in its tracking reference."""
        reference = (picking.carrier_tracking_ref or "").strip()
        if not reference:
            raise UserError(
                _("Enter the Packlink PRO reference in the Tracking Reference field.")
            )
        details = PacklinkProRequest(self).get_shipment_details(reference)
        vals = self._packlink_picking_vals_from_details(details)
        vals["carrier_tracking_ref"] = reference
        picking.write(vals)
        source = details.get("source")
        lines = [
            _("Data updated from Packlink PRO shipment %s.") % reference,
            _("Status: %s") % (details.get("state") or "-"),
            _("Service: %s") % (vals["packlink_pro_service_selected"] or "-"),
            _("Carrier tracking number: %s")
            % (", ".join(details.get("trackings") or []) or "-"),
            _("Price: %(price)s %(currency)s")
            % {
                "price": vals.get("carrier_price", "-"),
                "currency": details.get("currency") or "",
            },
            _("Estimated delivery date: %s")
            % (details.get("estimated_delivery_date") or "-"),
        ]
        # Shipments created on the Packlink PRO website have "PRO" as source
        if (
            source
            and source != details.get("platform")
            and source not in (picking.origin or "", picking.name)
        ):
            lines.append(
                _(
                    "Warning: this Packlink PRO shipment was created for %(source)s, "
                    "not for %(origin)s."
                )
                % {"source": source, "origin": picking.origin or picking.name}
            )
        picking.message_post(body=Markup("<br/>").join(lines))
        return details

    def packlink_pro_cancel_shipment(self, pickings):
        raise UserError(
            _(
                "Packlink PRO shipments cannot be cancelled from Odoo. "
                "Please cancel them in Packlink PRO."
            )
        )

    def _packlink_attach_pdf(self, picking, prefix, response):
        return self.env["ir.attachment"].create(
            {
                "name": f"{prefix}-{picking.group_id.name or picking.name}.pdf",
                "type": "binary",
                "res_model": picking._name,
                "res_id": picking.id,
                "datas": base64.b64encode(response.content),
            }
        )

    def packlink_pro_get_label(self, pickings):
        request = PacklinkProRequest(self)
        for picking in pickings:
            response = request.get_label(
                picking.carrier_tracking_ref or picking.packlink_pro_reference
            )
            self._packlink_attach_pdf(picking, "label", response)

    def packlink_pro_get_customs(self, pickings):
        request = PacklinkProRequest(self)
        for picking in pickings:
            invoice_id = picking.packlink_pro_customs_invoice_id
            reference = picking.carrier_tracking_ref or picking.packlink_pro_reference
            if not invoice_id and reference:
                details = request.get_shipment_details(reference)
                invoice_id = (details.get("customs") or {}).get("customs_invoice_id")
            if not invoice_id:
                raise UserError(
                    _("Shipment %s has no customs invoice in Packlink PRO.")
                    % picking.name
                )
            response = request.get_customs(invoice_id)
            if response:
                self._packlink_attach_pdf(picking, "customs", response)

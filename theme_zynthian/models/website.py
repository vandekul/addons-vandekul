# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import logging

from odoo import _, api, models
from odoo.http import request
from odoo.tools import format_amount

_logger = logging.getLogger(__name__)


def _norm(name):
    return (name or "").strip().lower()


class Website(models.Model):
    _inherit = "website"

    def _zyn_visitor_country(self):
        """Country used for the taxes shown to the current visitor: the one of
        the fiscal position, else the geolocated one (public user) or the
        customer's one, else the company's country."""
        self.ensure_one()
        country = self.fiscal_position_id.country_id
        if not country:
            if request and request.geoip.country_code and self.env.user._is_public():
                country = self.env["res.country"].search(
                    [("code", "=", request.geoip.country_code)], limit=1
                )
            else:
                country = self.env.user.partner_id.country_id
        return country or self.company_id.country_id

    @api.model
    def _zyn_buy_block_info_for_request(self, product_template):
        """Buy block info for the QWeb templates. Empty outside a website
        request (e.g. the website builder renders the snippets panel through
        /web/dataset/call_kw, without request.website) or if anything fails:
        the template then shows its default prices and s_zyn_buy.js fills in
        the visitor's ones."""
        website = request and getattr(request, "website", None)
        if not website or not product_template:
            return {}
        try:
            with self.env.cr.savepoint():
                return website._zyn_buy_block_info(product_template)
        except Exception:
            _logger.exception("theme_zynthian: could not compute the buy block prices")
            return {}

    def _zyn_buy_block_info(self, product_template):
        """Prices of the buy block (theme_zynthian.s_zyn_buy) for the current
        visitor, with the website tax display (included / excluded) and the
        fiscal position applied, plus a short note with the VAT rate and the
        country it is computed for."""
        self.ensure_one()
        template = product_template.sudo()
        assembly_ptavs = template.attribute_line_ids.filtered(
            lambda line: _norm(line.attribute_id.name) == "assembly"
        ).product_template_value_ids
        kit_ptav = assembly_ptavs.filtered(lambda v: _norm(v.name) == "diy kit")[:1]
        assembly_ptav = assembly_ptavs.filtered(
            lambda v: _norm(v.name) == "assembly & testing service"
        )[:1]

        # Cheapest/first combination ("from" price), with the DIY kit option
        combination = template._get_first_possible_combination()
        if kit_ptav:
            combination = (combination - assembly_ptavs) | kit_ptav
        kit_info = template._get_combination_info(combination=combination)
        currency = kit_info["currency"]
        kit_price = kit_info["price"]

        assembly_extra = None
        if assembly_ptav:
            assembly_info = template._get_combination_info(
                combination=(combination - assembly_ptavs) | assembly_ptav
            )
            assembly_extra = assembly_info["price"] - kit_price

        # VAT note
        taxes = kit_info.get("taxes") or self.env["account.tax"]
        rates = [t.amount for t in taxes if t.amount_type == "percent" and t.amount]
        rate = sum(rates)
        rate_txt = ("%.2f" % rate).rstrip("0").rstrip(".")
        country = self._zyn_visitor_country()
        country_name = country.name or ""
        if not rate:
            tax_note = _("No VAT applied (%(country)s)", country=country_name)
        elif self.show_line_subtotals_tax_selection == "tax_excluded":
            tax_note = _("Prices without VAT · %(rate)s%% VAT (%(country)s) added at checkout",
                         rate=rate_txt, country=country_name)
        else:
            tax_note = _("VAT included: %(rate)s%% (%(country)s)",
                         rate=rate_txt, country=country_name)

        def fmt(amount):
            return format_amount(self.env, amount, currency)

        return {
            "kit_price": kit_price,
            "kit_price_fmt": fmt(kit_price),
            "assembly_extra": assembly_extra,
            "assembly_extra_fmt": "+" + fmt(assembly_extra) if assembly_extra is not None else False,
            "assembly_total_fmt": fmt(kit_price + assembly_extra) if assembly_extra is not None else False,
            "tax_rate": rate,
            "tax_included": self.show_line_subtotals_tax_selection != "tax_excluded",
            "country": country_name,
            "country_code": country.code or "",
            "tax_note": tax_note,
        }

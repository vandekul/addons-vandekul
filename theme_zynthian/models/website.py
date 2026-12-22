# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import logging
import math

from odoo import _, api, fields, models
from odoo.http import request
from odoo.tools import format_amount

_logger = logging.getLogger(__name__)


# Mailing list of the assembly service waiting list (For keys page)
ZYN_ASSEMBLY_LIST_PARAM = "theme_zynthian.assembly_mailing_list_id"

# Session key of the shipping country chosen by the visitor on the product page
ZYN_SHIP_COUNTRY_KEY = "zyn_ship_country_id"

# Import costs paid by the customer on delivery (approximate, amounts in EUR):
#   govt = amount * rate + fixed ;  carrier = max(min_fee, govt * fee_rate)
#   estimate = govt + carrier
# - US: 10% duty + CBP fee (2.77 USD) + carrier handling fee (2.5% of the
#   duties, at least 17.50 USD); USD converted at 1.09.
# - GB: 20% import VAT (no duty: goods of EU origin, EU-UK trade agreement)
#   + carrier handling fee (FedEx: 12.90 GBP for 43-524 GBP of VAT, ~15 EUR).
#   Explained on /shipping-to-the-uk (theme_zynthian.page_shipping_uk_view).
# - BR: 60% import duty (RTS, shop not in "Remessa Conforme") + state ICMS
#   (17-20%, "por dentro": (value + duty) / (1 - rate) * rate), estimated at
#   18%: 0.60 + 1.60 * 0.18 / 0.82 = 0.95 of the value; + carrier fees (FedEx
#   DDA 25.86 USD, UPS clearance 42.02 USD + ~5 USD, ~35 EUR on average).
#   Explained on /shipping-to-brazil (theme_zynthian.page_shipping_br_view).
# Other countries outside the EU: only a notice, no estimate.
ZYN_IMPORT_COSTS = {
    "US": {"rate": 0.10, "fixed": 2.54, "min_fee": 16.06, "fee_rate": 0.025},
    "GB": {"rate": 0.20, "fixed": 0.0, "min_fee": 15.0, "fee_rate": 0.0},
    "BR": {"rate": 0.95, "fixed": 0.0, "min_fee": 35.0, "fee_rate": 0.0},
}


def _norm(name):
    return (name or "").strip().lower()


class Website(models.Model):
    _inherit = "website"

    def _zyn_session_country(self):
        """Shipping country chosen by the (public) visitor on the product page."""
        country = self.env["res.country"]
        if not request or not self.env.user._is_public():
            return country
        country_id = request.session.get(ZYN_SHIP_COUNTRY_KEY)
        return country.sudo().browse(country_id).exists() if country_id else country

    def _zyn_ship_countries(self):
        return self.env["res.country"].sudo().search([])

    def _get_current_fiscal_position(self):
        # The shipping country chosen by the visitor wins over the geolocation:
        # prices, taxes and the cart follow it.
        country = self._zyn_session_country()
        if country:
            partner = self.env["res.partner"].new({"country_id": country.id})
            return self.env["account.fiscal.position"].sudo()._get_fiscal_position(partner)
        return super()._get_current_fiscal_position()

    def _zyn_visitor_country(self):
        """Country used for the taxes shown to the current visitor: the one
        chosen on the product page, else the one of the fiscal position, else
        the geolocated one (public user) or the customer's one, else the
        company's country."""
        self.ensure_one()
        country = self._zyn_session_country() or self.fiscal_position_id.country_id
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

    @api.model
    def _zyn_price_from_fmt(self, product_template_id):
        """"from [price]" of the home hero (span.o_zyn_price_from): the kit
        price for the current visitor (IP / chosen country), rendered on the
        server so the saved page never holds a visitor's price. False when
        it cannot be computed: the template then shows its default text."""
        template = self.env["product.template"].sudo().browse(int(product_template_id)).exists()
        return self._zyn_buy_block_info_for_request(template).get("kit_price_fmt") or False

    @api.model
    def _zyn_assembly_mailing_list(self):
        """Mailing list of the assembly service waiting list (system parameter
        theme_zynthian.assembly_mailing_list_id), used by the For keys page."""
        list_id = self.env["ir.config_parameter"].sudo().get_param(ZYN_ASSEMBLY_LIST_PARAM)
        lists = self.env["mailing.list"].sudo()
        return lists.browse(int(list_id)).exists() if (list_id or "").isdigit() else lists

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

        tax_info = self._zyn_tax_info(kit_info.get("taxes"))

        def fmt(amount):
            return format_amount(self.env, amount, currency)

        return {
            "kit_price": kit_price,
            "kit_price_fmt": fmt(kit_price),
            "assembly_extra": assembly_extra,
            "assembly_extra_fmt": "+" + fmt(assembly_extra) if assembly_extra is not None else False,
            "assembly_total_fmt": fmt(kit_price + assembly_extra) if assembly_extra is not None else False,
            **tax_info,
        }

    def _zyn_tax_info(self, taxes):
        """VAT rate of ``taxes`` (already mapped by the fiscal position) and a
        short note with the country it is computed for, e.g.
        "VAT included: 21% (Spain)"."""
        self.ensure_one()
        taxes = taxes or self.env["account.tax"]
        rate = sum(t.amount for t in taxes if t.amount_type == "percent" and t.amount)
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
        return {
            "country_id": country.id,
            # geolocated, not chosen by the visitor ("· detected")
            "country_detected": bool(
                request and request.geoip.country_code == country.code
                and self.env.user._is_public() and not self._zyn_session_country()
            ),
            "tax_rate": rate,
            "tax_included": self.show_line_subtotals_tax_selection != "tax_excluded",
            "country": country_name,
            "country_code": country.code or "",
            "tax_note": tax_note,
        }

    def _zyn_import_info(self, country, amount=None, currency=None):
        """Import costs paid on delivery for ``country``: "kind" (us, gb,
        non_eu or False when there are none), the formula parameters
        converted to ``currency`` (for s_zyn_product.js) and, when ``amount``
        is given, the estimate rounded up."""
        self.ensure_one()
        company = self.company_id
        currency = currency or self.currency_id or company.currency_id
        eu = self.env.ref("base.europe", raise_if_not_found=False)
        code = country.code or ""
        if not country or country == company.country_id or (eu and country in eu.country_ids):
            return {"kind": False}
        params = ZYN_IMPORT_COSTS.get(code)
        if not params:
            return {"kind": "non_eu"}
        eur = self.env.ref("base.EUR")
        date = fields.Date.context_today(self)

        def conv(value):
            return eur._convert(value, currency, company, date, round=False) if currency != eur else value

        params = dict(params, fixed=conv(params["fixed"]), min_fee=conv(params["min_fee"]))
        info = {
            "kind": code.lower(),
            "params": params,
            "currency": currency,
            "rate_pct": ("%.1f" % (params["rate"] * 100)).rstrip("0").rstrip("."),
        }
        if amount:
            govt = amount * params["rate"] + params["fixed"]
            estimate = math.ceil(govt + max(params["min_fee"], govt * params["fee_rate"]))
            # breakdown: the duty / VAT (rate x amount) and the fixed fees
            duty = min(math.floor(amount * params["rate"] + 0.5), estimate)  # as Math.round (JS)
            info.update(
                estimate=estimate,
                estimate_fmt=self._zyn_format_round(estimate, currency),
                base_fmt=self._zyn_format_round(math.floor(amount + 0.5), currency),
                duty_fmt=self._zyn_format_round(duty, currency),
                fees_fmt=self._zyn_format_round(estimate - duty, currency),
            )
        return info

    @api.model
    def _zyn_format_round(self, amount, currency):
        """Whole amount with the currency symbol, e.g. "64 €" or "$64"."""
        if currency.position == "before":
            return "%s%s" % (currency.symbol, amount)
        return "%s\N{NO-BREAK SPACE}%s" % (amount, currency.symbol)

    def _zyn_import_info_safe(self, country=None, amount=None, currency=None, order=None):
        """_zyn_import_info for the QWeb templates (never breaks the page):
        for ``country`` (default: the visitor's one) or for the cart ``order``
        (its shipping country and total)."""
        try:
            with self.env.cr.savepoint():
                if order:
                    country = self._zyn_order_country(order)
                    amount, currency = order.amount_total, order.currency_id
                return self._zyn_import_info(country or self._zyn_visitor_country(), amount, currency)
        except Exception:
            _logger.exception("theme_zynthian: could not compute the import costs")
            return {"kind": False}

    def _zyn_order_country(self, order):
        """Shipping country of the cart: its delivery address, else the
        visitor's one (product page choice, geolocation...)."""
        self.ensure_one()
        partner = order.partner_shipping_id
        if partner and partner != self.user_id.partner_id and partner.country_id:
            return partner.country_id
        return self._zyn_visitor_country()

    def _zyn_tax_info_safe(self, taxes):
        """_zyn_tax_info for the QWeb templates: never breaks the page."""
        try:
            with self.env.cr.savepoint():
                return self._zyn_tax_info(taxes)
        except Exception:
            _logger.exception("theme_zynthian: could not compute the VAT note")
            return {}

# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from markupsafe import Markup

from odoo import _, http
from odoo.http import request
from odoo.tools import email_normalize

from ..models.website import ZYN_SHIP_COUNTRY_KEY


class ZynthianBuyBlock(http.Controller):

    @http.route("/theme_zynthian/buy_block_info", type="json", auth="public", website=True)
    def buy_block_info(self, product_template_id):
        """Prices and VAT note of the buy block for the current visitor
        (fiscal position from the customer address or the geolocation)."""
        template = request.env["product.template"].browse(int(product_template_id)).exists()
        if not template or not template.sudo().is_published or not template.sudo().sale_ok:
            return {}
        info = request.website._zyn_buy_block_info(template)
        # "Ecommerce Description" of the product, shown in the buy block (kept
        # up to date even after the page is saved from the website builder)
        info["description_ecommerce"] = template.sudo().description_ecommerce or ""
        # "Ship to" selector of the buy block (public visitors, as on the
        # product page)
        if request.env.user._is_public():
            info["countries"] = [
                {"id": country.id, "name": country.name}
                for country in request.website._zyn_ship_countries()
            ]
        return info

    @http.route("/theme_zynthian/ship_country", type="json", auth="public", website=True)
    def ship_country(self, country_id=None):
        """Shipping country chosen on the product page (public visitors): it
        sets the fiscal position, so the prices and the VAT follow it, and an
        open cart is updated with it."""
        if not request.env.user._is_public():
            return {}
        country = request.env["res.country"].sudo().browse(int(country_id or 0)).exists()
        if country:
            request.session[ZYN_SHIP_COUNTRY_KEY] = country.id
        else:
            request.session.pop(ZYN_SHIP_COUNTRY_KEY, None)

        website = request.website
        order = website.sale_get_order()
        if order and order.state == "draft":
            fpos = website._get_current_fiscal_position()
            if order.fiscal_position_id != fpos:
                order.fiscal_position_id = fpos
                order._recompute_taxes()
                order._recompute_prices()
        return {"country_id": country.id}


ZYN_KEYS_PLACES = ("At home", "In a band", "Church or choir", "Session and studio", "Teaching")


class ZynthianKeysWaitlist(http.Controller):

    @http.route("/theme_zynthian/keys_waitlist", type="json", auth="public", website=True)
    def keys_waitlist(self, email, name="", keyboard="", place="", consent=False, website_url="", **post):
        """Waitlist of the /for-keys page: subscribes the visitor to the
        assembly service list and keeps the keyboard and the place where they
        play as a note on the mailing contact."""
        if website_url:  # honeypot filled: a bot, answer as if it worked
            return {"ok": True}
        if not request.env["ir.http"]._verify_request_recaptcha_token("website_mass_mailing_subscribe"):
            return {"error": _("Suspicious activity detected. Please try again later.")}
        email = email_normalize(email or "")
        if not email:
            return {"error": _("Please enter a valid email address.")}
        if not consent:
            return {"error": _("Please tick the box so we can email you.")}
        mailing_list = request.env["website"]._zyn_assembly_mailing_list()
        if not mailing_list:
            return {"error": _("The waitlist is not open yet.")}

        name = (name or "").strip()[:128]
        keyboard = (keyboard or "").strip()[:128]
        place = place if place in ZYN_KEYS_PLACES else ""

        Contacts = request.env["mailing.contact"].sudo()
        contact = Contacts.search([("email", "=ilike", email)], limit=1)
        if not contact:
            contact = Contacts.create({"name": name or email, "email": email})
        elif name and (not contact.name or contact.name == contact.email):
            contact.name = name
        subscription = contact.subscription_ids.filtered(lambda s: s.list_id == mailing_list)
        if not subscription:
            request.env["mailing.subscription"].sudo().create({
                "contact_id": contact.id,
                "list_id": mailing_list.id,
            })
        elif subscription.opt_out:
            subscription.opt_out = False

        details = [(_("Keyboard"), keyboard), (_("Where they play"), place)]
        lines = Markup("").join(
            Markup("<li>%s: %s</li>") % (label, value) for label, value in details if value
        )
        contact.message_post(
            body=Markup("<p>%s</p><ul>%s</ul>") % (_("Joined the keys waitlist (/for-keys)."), lines),
            subtype_xmlid="mail.mt_note",
        )
        request.session["mass_mailing_email"] = email
        return {"ok": True}

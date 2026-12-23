/** @odoo-module **/
// Zynthian buy block (theme_zynthian.s_zyn_buy): product "Ecommerce
// Description", "from" price, VAT note and "Ship to" country of the visitor.
//
// Prices and the VAT note ("VAT included: 21% (Spain)") depend on the visitor
// (fiscal position from the chosen shipping country, the customer address or
// the geolocation), so they are asked to the server on every visit: the
// values saved in the page by the website builder are only a fallback.
// Public visitors can pick the shipping country, as on the product page: it is
// stored in the session and the page is reloaded with its prices.
// "Add to cart" is the standard website_sale button (product configurator).

import publicWidget from "@web/legacy/js/public/public_widget";
import { rpc } from "@web/core/network/rpc";
import { _t } from "@web/core/l10n/translation";

publicWidget.registry.ZynthianBuyBlock = publicWidget.Widget.extend({
    selector: ".s_zyn_buy",
    events: {
        "change .o_zyn_ship_country": "_onShipCountryChange",
    },

    async start() {
        const boxEl = this.el.querySelector("[data-product-template-id]");
        const productTemplateId = boxEl && parseInt(boxEl.dataset.productTemplateId);
        if (productTemplateId) {
            rpc("/theme_zynthian/buy_block_info", { product_template_id: productTemplateId })
                .then((info) => {
                    if (info && info.kit_price !== undefined && !this.isDestroyed()) {
                        this._applyInfo(info);
                    }
                })
                .catch(() => {});
        }
        return this._super(...arguments);
    },

    destroy() {
        // Leave the block as it was saved
        this.el.querySelector(".o_zyn_ship_to")?.remove();
        this._super(...arguments);
    },

    _applyInfo(info) {
        const descriptionEl = this.el.querySelector(".o_zyn_buy_description");
        if (descriptionEl && info.description_ecommerce && !this.editableMode) {
            // HTML field of the product, written by the shop managers
            descriptionEl.innerHTML = info.description_ecommerce;
        }
        const totalEl = this.el.querySelector(".o_zyn_buy_total");
        if (totalEl) {
            totalEl.textContent = info.kit_price_fmt;
        }
        const taxEl = this.el.querySelector(".o_zyn_buy_tax_rate");
        if (taxEl && info.tax_note) {
            taxEl.textContent = info.tax_note;
        }
        const taxBoxEl = this.el.querySelector(".o_zyn_buy_tax");
        if (taxBoxEl && info.countries && !this.editableMode) {
            this._renderShipTo(taxBoxEl, info);
        }
    },

    _renderShipTo(taxBoxEl, info) {
        taxBoxEl.querySelector(".o_zyn_ship_to")?.remove();
        const label = document.createElement("label");
        label.className = "o_zyn_ship_to";
        const text = document.createElement("span");
        text.textContent = _t("Ship to");
        const select = document.createElement("select");
        select.className = "o_zyn_ship_country";
        select.setAttribute("aria-label", _t("Shipping country"));
        for (const country of info.countries) {
            const option = new Option(country.name, country.id);
            option.selected = country.id === info.country_id;
            select.add(option);
        }
        label.append(text, select);
        if (info.country_detected) {
            const detected = document.createElement("span");
            detected.className = "o_zyn_ship_detected";
            detected.textContent = _t("· detected");
            label.append(detected);
        }
        // the generic hint is replaced by the selector
        taxBoxEl.querySelector(".o_zyn_buy_tax_hint")?.classList.add("d-none");
        taxBoxEl.append(label);
    },

    async _onShipCountryChange(ev) {
        const select = ev.currentTarget;
        select.disabled = true;
        try {
            await rpc("/theme_zynthian/ship_country", { country_id: parseInt(select.value) });
            window.location.reload();
        } catch {
            select.disabled = false;
        }
    },
});

export default publicWidget.registry.ZynthianBuyBlock;

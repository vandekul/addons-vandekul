/** @odoo-module **/
// Zynthian product page (theme_zynthian.product):
// - notes of the selected options, refreshed on every change of the options;
// - shipping country selector: stored in the session (fiscal position) and the
//   page is reloaded, so prices, VAT note and US note follow it;
// - estimate of the import costs paid on delivery (US, UK), recomputed every
//   time the price changes. The formula and its parameters (in the currency
//   of the price) come from website._zyn_import_info (theme_zynthian), through
//   the data attributes of the note.

import { rpc } from "@web/core/network/rpc";
import publicWidget from "@web/legacy/js/public/public_widget";
import "@website_sale/js/website_sale";

/**
 * Import costs paid on delivery for ``amount``, rounded up:
 * govt = amount * rate + fixed; carrier = max(minFee, govt * feeRate).
 */
export function importCost(amount, { rate, fixed, minFee, feeRate }) {
    if (!amount) {
        return 0;
    }
    const govt = amount * rate + fixed;
    return Math.ceil(govt + Math.max(minFee, govt * feeRate));
}

publicWidget.registry.WebsiteSale.include({
    /**
     * Notes of the selected options (zyn_option_notes, added to the
     * combination info by theme_zynthian).
     */
    _onChangeCombination(ev, $parent, combination) {
        const res = this._super(...arguments);
        const notesEl = $parent && $parent[0]?.querySelector(".o_zyn_product_notes");
        if (notesEl && Array.isArray(combination?.zyn_option_notes)) {
            notesEl.replaceChildren(
                ...combination.zyn_option_notes.map((note) => {
                    const li = document.createElement("li");
                    li.textContent = note;
                    return li;
                })
            );
            notesEl.classList.toggle("d-none", !combination.zyn_option_notes.length);
        }
        return res;
    },
});

publicWidget.registry.ZynthianProduct = publicWidget.Widget.extend({
    selector: ".o_zyn_product",
    events: {
        "change .o_zyn_ship_country": "_onShipCountryChange",
    },

    start() {
        this.noteEl = this.el.querySelector(".o_zyn_import_note[data-rate]");
        this.priceEl = this.el.querySelector(".js_main_product .product_price .oe_price");
        if (this.noteEl && this.priceEl) {
            this._update();
            this.observer = new MutationObserver(() => this._update());
            this.observer.observe(this.priceEl, { childList: true, subtree: true, characterData: true });
        }
        return this._super(...arguments);
    },

    destroy() {
        this.observer?.disconnect();
        this._super(...arguments);
    },

    async _onShipCountryChange(ev) {
        const select = ev.currentTarget;
        select.disabled = true;
        try {
            await rpc("/theme_zynthian/ship_country", { country_id: parseInt(select.value) });
            // the options stay selected: website_sale keeps them in the URL hash
            window.location.reload();
        } catch {
            select.disabled = false;
        }
    },

    _update() {
        const valueEl = this.priceEl.querySelector(".oe_currency_value") || this.priceEl;
        // "1,234.56" or "1.234,56" -> 1234.56
        const txt = (valueEl.textContent || "").replace(/[^\d.,]/g, "");
        const normalized = /,\d{1,2}$/.test(txt)
            ? txt.replace(/\./g, "").replace(",", ".")
            : txt.replace(/,/g, "");
        const data = this.noteEl.dataset;
        const amount = parseFloat(normalized);
        const rate = parseFloat(data.rate) || 0;
        const cost = importCost(amount, {
            rate,
            fixed: parseFloat(data.fixed) || 0,
            minFee: parseFloat(data.minFee) || 0,
            feeRate: parseFloat(data.feeRate) || 0,
        });
        const estimateEl = this.noteEl.querySelector(".o_zyn_import_estimate");
        if (cost && estimateEl) {
            const fmt = (value) =>
                data.position === "before" ? `${data.symbol}${value}` : `${value}\u00a0${data.symbol}`;
            const duty = Math.min(Math.round(amount * rate), cost);
            const set = (selector, value) => {
                const el = estimateEl.querySelector(selector);
                if (el) {
                    el.textContent = fmt(value);
                }
            };
            set(".o_zyn_import_amount", cost);
            set(".o_zyn_import_base", Math.round(amount));
            set(".o_zyn_import_duty", duty);
            set(".o_zyn_import_fees", cost - duty);
            estimateEl.classList.remove("d-none");
        }
    },
});

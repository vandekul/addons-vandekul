/** @odoo-module **/
// Zynthian product page (theme_zynthian.product):
// - notes of the selected options, refreshed on every change of the options;
// - shipping country selector: stored in the session (fiscal position) and the
//   page is reloaded, so prices and VAT note follow it.

import { rpc } from "@web/core/network/rpc";
import publicWidget from "@web/legacy/js/public/public_widget";
import "@website_sale/js/website_sale";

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
});

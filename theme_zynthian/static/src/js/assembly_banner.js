/** @odoo-module **/
// Assembly service banner (theme_zynthian.assembly_banner): the close button
// hides it for this browser (localStorage).

import publicWidget from "@web/legacy/js/public/public_widget";

const STORAGE_KEY = "zyn_assembly_banner_closed";

function isClosed() {
    try {
        return window.localStorage.getItem(STORAGE_KEY) === "1";
    } catch {
        return false;
    }
}

publicWidget.registry.ZynthianAssemblyBanner = publicWidget.Widget.extend({
    selector: "#o_zyn_assembly_banner",
    events: {
        "click .o_zyn_assembly_banner_close": "_onClose",
    },

    start() {
        if (isClosed()) {
            this.el.classList.add("d-none");
        }
        return this._super(...arguments);
    },

    _onClose() {
        this.el.classList.add("d-none");
        try {
            window.localStorage.setItem(STORAGE_KEY, "1");
        } catch {
            // private mode: hidden for this page only
        }
    },
});

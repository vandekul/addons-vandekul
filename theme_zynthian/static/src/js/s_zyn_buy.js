/** @odoo-module **/
// Zynthian buy block (theme_zynthian.s_zyn_buy): DIY kit / assembly service
// switch. Updates the total, the texts that depend on the option and the
// "Add to cart" link (product page with the "Assembly" value preselected).
//
// Prices and the VAT note ("VAT included: 21% (Spain)") depend on the visitor
// (fiscal position from the customer address or the geolocation), so they are
// asked to the server on every visit: the values saved in the page by the
// website builder are only a fallback.

import publicWidget from "@web/legacy/js/public/public_widget";
import { rpc } from "@web/core/network/rpc";

const infoPromises = {};
function getBuyBlockInfo(productTemplateId) {
    if (!productTemplateId) {
        return Promise.resolve({});
    }
    if (!infoPromises[productTemplateId]) {
        infoPromises[productTemplateId] = rpc("/theme_zynthian/buy_block_info", {
            product_template_id: productTemplateId,
        }).catch(() => ({}));
    }
    return infoPromises[productTemplateId];
}

publicWidget.registry.ZynthianBuyBlock = publicWidget.Widget.extend({
    selector: ".s_zyn_buy",
    events: {
        "click .o_zyn_buy_option": "_onClickOption",
    },

    async start() {
        this.ctaEl = this.el.querySelector(".o_zyn_buy_cta");
        this.totalEl = this.el.querySelector(".o_zyn_buy_total");
        this.baseHref = this.ctaEl ? this.ctaEl.getAttribute("href").split("#")[0] : "";
        this.info = {};
        const activeEl =
            this.el.querySelector(".o_zyn_buy_option.active") ||
            this.el.querySelector(".o_zyn_buy_option");
        if (activeEl) {
            this._select(activeEl);
        }
        const cardEl = this.el.querySelector("[data-product-template-id]");
        getBuyBlockInfo(cardEl && parseInt(cardEl.dataset.productTemplateId)).then((info) => {
            if (!info || info.kit_price === undefined || this.isDestroyed()) {
                return;
            }
            this.info = info;
            this._applyInfo();
        });
        return this._super(...arguments);
    },

    destroy() {
        // Leave the snippet as it was saved (first option active, base link)
        const firstEl = this.el.querySelector(".o_zyn_buy_option");
        if (firstEl) {
            this._select(firstEl);
        }
        if (this.ctaEl) {
            this.ctaEl.setAttribute("href", this.baseHref);
        }
        this._super(...arguments);
    },

    _applyInfo() {
        const info = this.info;
        const kitEl = this.el.querySelector('.o_zyn_buy_option[data-zyn-option="kit"]');
        const assemblyEl = this.el.querySelector('.o_zyn_buy_option[data-zyn-option="assembly"]');
        if (kitEl) {
            kitEl.querySelector(".o_zyn_buy_option_price").textContent = info.kit_price_fmt;
        }
        if (assemblyEl && info.assembly_extra_fmt) {
            assemblyEl.dataset.zynExtra = info.assembly_extra;
            assemblyEl.querySelector(".o_zyn_buy_option_price").textContent = info.assembly_extra_fmt;
        }
        if (this.totalEl) {
            this.totalEl.dataset.zynBase = info.kit_price;
        }
        const taxEl = this.el.querySelector(".o_zyn_buy_tax_rate");
        if (taxEl && info.tax_note) {
            taxEl.textContent = info.tax_note;
        }
        const activeEl = this.el.querySelector(".o_zyn_buy_option.active");
        if (activeEl) {
            this._select(activeEl);
        }
    },

    _select(optionEl) {
        const option = optionEl.dataset.zynOption;
        for (const el of this.el.querySelectorAll(".o_zyn_buy_option")) {
            const selected = el === optionEl;
            el.classList.toggle("active", selected);
            el.setAttribute("aria-pressed", selected ? "true" : "false");
        }
        for (const el of this.el.querySelectorAll("[data-zyn-show]")) {
            el.classList.toggle("d-none", el.dataset.zynShow !== option);
        }
        if (this.totalEl) {
            if (option === "assembly" && this.info.assembly_total_fmt) {
                this.totalEl.textContent = this.info.assembly_total_fmt;
            } else if (option !== "assembly" && this.info.kit_price_fmt) {
                this.totalEl.textContent = this.info.kit_price_fmt;
            } else {
                const base = parseFloat(this.totalEl.dataset.zynBase) || 0;
                const extra = parseFloat(optionEl.dataset.zynExtra) || 0;
                this.totalEl.textContent = `${(base + extra).toFixed(2)} €`;
            }
        }
        if (this.ctaEl && this.baseHref) {
            const valueId = optionEl.dataset.attributeValueId;
            this.ctaEl.setAttribute(
                "href",
                valueId ? `${this.baseHref}#attribute_values=${valueId}` : this.baseHref
            );
        }
    },

    _onClickOption(ev) {
        ev.preventDefault();
        this._select(ev.currentTarget);
    },
});

// "from 395 €" in the hero (and anywhere else): price of the kit for the visitor
publicWidget.registry.ZynthianPriceFrom = publicWidget.Widget.extend({
    selector: ".o_zyn_price_from[data-product-template-id]",

    start() {
        getBuyBlockInfo(parseInt(this.el.dataset.productTemplateId)).then((info) => {
            if (info && info.kit_price_fmt && !this.isDestroyed()) {
                this.el.textContent = info.kit_price_fmt;
            }
        });
        return this._super(...arguments);
    },
});

export default publicWidget.registry.ZynthianBuyBlock;

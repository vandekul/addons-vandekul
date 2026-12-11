/** @odoo-module **/
// "For keyboard players" page (theme_zynthian.page_for_keys_view):
// play buttons of the sound demos and the waitlist form.

import { _t } from "@web/core/l10n/translation";
import publicWidget from "@web/legacy/js/public/public_widget";
import { rpc } from "@web/core/network/rpc";
import { ReCaptcha } from "@google_recaptcha/js/recaptcha";

function setPlaying(button, playing) {
    button.setAttribute("aria-pressed", playing ? "true" : "false");
    button.classList.toggle("o_zyn_playing", playing);
    const icon = button.querySelector(".fa");
    icon.classList.toggle("fa-play", !playing);
    icon.classList.toggle("fa-pause", playing);
}

publicWidget.registry.ZynthianKeysSounds = publicWidget.Widget.extend({
    selector: ".o_zyn_keys_page",
    disabledInEditableMode: true,
    events: {
        "click .o_zyn_keys_play": "_onPlay",
    },

    start() {
        this._onEnded = (ev) => {
            const button = ev.target.closest(".o_zyn_keys_sound")?.querySelector(".o_zyn_keys_play");
            if (button) {
                setPlaying(button, false);
            }
        };
        for (const audio of this.el.querySelectorAll(".o_zyn_keys_sound audio")) {
            audio.addEventListener("ended", this._onEnded);
            audio.addEventListener("pause", this._onEnded);
        }
        return this._super(...arguments);
    },

    destroy() {
        for (const audio of this.el.querySelectorAll(".o_zyn_keys_sound audio")) {
            audio.pause();
            audio.removeEventListener("ended", this._onEnded);
            audio.removeEventListener("pause", this._onEnded);
        }
        this._super(...arguments);
    },

    _onPlay(ev) {
        const button = ev.currentTarget;
        const audio = button.closest(".o_zyn_keys_sound").querySelector("audio");
        if (!audio) {
            return;
        }
        if (!audio.paused) {
            audio.pause();
            return;
        }
        for (const other of this.el.querySelectorAll(".o_zyn_keys_sound audio")) {
            if (other !== audio && !other.paused) {
                other.pause();
            }
        }
        setPlaying(button, true);
        audio.play().catch(() => setPlaying(button, false));
    },
});

publicWidget.registry.ZynthianKeysWaitlist = publicWidget.Widget.extend({
    selector: ".o_zyn_keys_waitlist",
    disabledInEditableMode: true,
    events: {
        submit: "_onSubmit",
    },

    init() {
        this._super(...arguments);
        this._recaptcha = new ReCaptcha();
    },

    async willStart() {
        this._recaptcha.loadLibs();
        return this._super(...arguments);
    },

    _showError(message) {
        const errorEl = this.el.querySelector(".o_zyn_keys_waitlist_error");
        errorEl.textContent = message || "";
        errorEl.classList.toggle("d-none", !message);
    },

    async _onSubmit(ev) {
        ev.preventDefault();
        const form = this.el;
        if (form.tagName !== "FORM") {
            return;
        }
        const emailEl = form.querySelector("input[name='email']");
        const consentEl = form.querySelector("input[name='consent']");
        if (!emailEl.checkValidity() || !emailEl.value.trim()) {
            this._showError(_t("Please enter a valid email address."));
            emailEl.focus();
            return;
        }
        if (!consentEl.checked) {
            this._showError(_t("Please tick the box so we can email you."));
            consentEl.focus();
            return;
        }
        this._showError("");
        const button = form.querySelector("button[type='submit']");
        button.disabled = true;
        try {
            const tokenObj = await this._recaptcha.getToken("website_mass_mailing_subscribe");
            if (tokenObj.error) {
                this._showError(tokenObj.error);
                return;
            }
            const value = (name) => form.querySelector(`[name='${name}']`).value;
            const result = await rpc("/theme_zynthian/keys_waitlist", {
                name: value("name"),
                email: value("email"),
                keyboard: value("keyboard"),
                place: value("place"),
                website_url: value("website_url"),
                consent: consentEl.checked,
                recaptcha_token_response: tokenObj.token,
            });
            if (result.error) {
                this._showError(result.error);
                return;
            }
            form.querySelector(".o_zyn_keys_waitlist_fields").classList.add("d-none");
            const done = form.querySelector(".o_zyn_keys_waitlist_done");
            done.classList.remove("d-none");
            done.setAttribute("tabindex", "-1");
            done.focus();
        } catch {
            this._showError(_t("Something went wrong. Please try again."));
        } finally {
            button.disabled = false;
        }
    },
});

# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Assembly service banner: use the existing mailing list "Service Building
Zynthian V5.1" (system parameter theme_zynthian.assembly_mailing_list_id)
and drop the "Assembly Service" list created by 18.0.1.8.0 if still empty."""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

PARAM = "theme_zynthian.assembly_mailing_list_id"
LIST_NAME = "Service Building Zynthian V5.1"


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    params = env["ir.config_parameter"]
    if not params.get_param(PARAM):
        mailing_list = env["mailing.list"].search([("name", "=", LIST_NAME)], limit=1)
        if mailing_list:
            params.set_param(PARAM, str(mailing_list.id))
            _logger.info("theme_zynthian: assembly banner uses mailing list %s", mailing_list.id)
        else:
            _logger.warning("theme_zynthian: mailing list %r not found, no assembly banner", LIST_NAME)

    old_list = env.ref("theme_zynthian.mailing_list_assembly_service", raise_if_not_found=False)
    if old_list and not old_list.subscription_ids:
        old_list.unlink()
        _logger.info("theme_zynthian: empty 'Assembly Service' mailing list removed")

# Copyright 2024 Susanna Fort (https://github.com/vandekul)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
import logging

import requests

from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

TEST_PATH = "https://apisandbox.packlink.com"
PROD_PATH = "https://api.packlink.com"
TIMEOUT = 60


class PacklinkProRequest:
    """Thin client for the Packlink PRO REST API."""

    def __init__(self, carrier):
        self.carrier_id = carrier
        self.env = carrier.env
        path = PROD_PATH if carrier.prod_environment else TEST_PATH
        self.headers = {
            "Authorization": carrier.packlink_pro_api or "",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        self.urls = {
            "services": path + "/pro/services",
            "create_order": path + "/v1/orders",
            "create_draft": path + "/v1/shipments",
            "shipment_detail": path + "/v1/shipments/{reference}",
            "label": path + "/v1/shipments/{reference}/labels",
            "customs_unions": path + "/v1/customs-unions/search-by-postal-code",
            "customs_invoice": path + "/v1/customs-invoices",
            "customs_invoice_download": path + "/v1/customs-invoices/{id}/download",
        }

    def _send_api_request(self, request_type, url, data=None):
        _logger.debug("Packlink PRO %s %s: %s", request_type, url, data)
        try:
            if request_type == "GET":
                res = requests.get(url=url, headers=self.headers, timeout=TIMEOUT)
            elif request_type == "DELETE":
                res = requests.delete(url=url, headers=self.headers, timeout=TIMEOUT)
            elif request_type == "POST":
                res = requests.post(
                    url=url, headers=self.headers, json=data or {}, timeout=TIMEOUT
                )
            else:
                raise UserError(
                    self.env._(
                        "Unsupported request type, use 'GET', 'POST' or 'DELETE'."
                    )
                )
        except requests.exceptions.Timeout as error:
            raise UserError(
                self.env._("Timeout: Packlink PRO did not reply within %s seconds.")
                % TIMEOUT
            ) from error
        except requests.exceptions.RequestException as error:
            raise UserError(
                self.env._("Packlink PRO connection error: %s") % error
            ) from error
        try:
            result = res.json()
        except ValueError:
            result = res.text
        self.carrier_id.log_xml(f"{request_type} {url}\n{data}", "packlink_pro_request")
        self.carrier_id.log_xml(result, "packlink_pro_response")
        if not res.ok:
            raise UserError(
                self.env._("Packlink PRO error %(code)s: %(result)s")
                % {"code": res.status_code, "result": result}
            )
        return res

    def get_services(self, vals):
        return self._send_api_request("POST", self.urls["services"], vals).json()

    def post_create_draft(self, vals):
        return self._send_api_request("POST", self.urls["create_draft"], vals).json()

    def post_create_order(self, vals):
        return self._send_api_request("POST", self.urls["create_order"], vals).json()

    def get_shipment_details(self, reference, missing_ok=False):
        """Return the shipment details, or None when ``missing_ok`` and the
        shipment does not exist in Packlink PRO."""
        url = self.urls["shipment_detail"].format(reference=reference)
        if missing_ok:
            res = requests.get(url=url, headers=self.headers, timeout=TIMEOUT)
            if res.status_code == 404:
                return None
        return self._send_api_request("GET", url).json()

    def delete_shipment(self, reference):
        """Delete a shipment that is still a draft."""
        url = self.urls["shipment_detail"].format(reference=reference)
        result = self._send_api_request("DELETE", url).json()
        shipments = result.get("shipments") or [{}]
        if "KO" in (result.get("status"), shipments[0].get("status")):
            raise UserError(
                self.env._("Packlink PRO could not delete shipment %(ref)s: %(msg)s")
                % {
                    "ref": reference,
                    "msg": shipments[0].get("message") or result,
                }
            )
        return result

    def get_label(self, reference):
        """Download the first label PDF of a shipment."""
        url = self.urls["label"].format(reference=reference)
        labels = self._send_api_request("GET", url).json()
        if not labels:
            raise UserError(
                self.env._("Packlink PRO has no label yet for shipment %s.") % reference
            )
        result = requests.get(url=labels[0], timeout=TIMEOUT)
        if not result.ok:
            raise UserError(
                self.env._(
                    "The label of shipment %(reference)s could not be downloaded "
                    "(HTTP %(code)s). Labels of old shipments are deleted by the "
                    "carrier after some time."
                )
                % {"reference": reference, "code": result.status_code}
            )
        return result

    def is_international(self, from_country, from_zip, to_country, to_zip):
        """Return True when origin and destination share no customs union."""
        vals = {
            "from": {"country_code": from_country, "postal_code": from_zip},
            "to": {"country_code": to_country, "postal_code": to_zip},
        }
        res = self._send_api_request("POST", self.urls["customs_unions"], vals)
        return not res.json().get("data")

    def post_customs_invoice(self, vals):
        """Create a customs invoice and return its identifier."""
        res = self._send_api_request("POST", self.urls["customs_invoice"], vals)
        invoice_id = res.json().get("id")
        if not invoice_id:
            raise UserError(
                self.env._("Packlink PRO did not return the customs invoice id: %s")
                % res.text
            )
        return invoice_id

    def get_customs(self, customs_invoice_id):
        """Download the customs invoice PDF."""
        url = self.urls["customs_invoice_download"].format(id=customs_invoice_id)
        check = requests.get(url=url, headers=self.headers, timeout=TIMEOUT)
        if check.status_code == 404:
            # Like labels, the PDF only exists once the shipment is paid
            raise UserError(
                self.env._(
                    "The customs invoice %s exists in Packlink PRO but its PDF is not "
                    "available yet. It is generated once the shipment is completed "
                    "and paid in Packlink PRO."
                )
                % customs_invoice_id
            )
        download_url = self._send_api_request("GET", url).json().get("url")
        if not download_url:
            return None
        pdf = requests.get(url=download_url, timeout=TIMEOUT)
        if not pdf.ok:
            raise UserError(
                self.env._("The customs invoice PDF could not be downloaded (HTTP %s).")
                % pdf.status_code
            )
        return pdf

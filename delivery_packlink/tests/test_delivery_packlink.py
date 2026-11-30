# Copyright 2024 Susanna Fort (https://github.com/vandekul)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
from unittest import mock

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

from ..models.delivery_carrier import packlink_format_zip

REQUESTS = "odoo.addons.delivery_packlink.models.packlink_pro_request.requests"
API = "https://api.packlink.com"


class FakeResponse:
    def __init__(self, data=None, status_code=200, content=b"%PDF-1.4"):
        self._data = data if data is not None else {}
        self.status_code = status_code
        self.ok = status_code < 400
        self.content = content
        self.text = str(self._data)

    def json(self):
        return self._data


@tagged("post_install", "-at_install")
class TestDeliveryPacklink(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.company = cls.env.company
        cls.company.partner_id.write(
            {
                "name": "Test Shop",
                "street": "Carrer Major 1",
                "city": "Reus",
                "zip": "43201",
                "country_id": cls.env.ref("base.es").id,
                "phone": "+34600000000",
                "email": "shop@example.com",
                "vat": "ESA12345674",
            }
        )
        cls.shipping_product = cls.env["product.product"].create(
            {"name": "Packlink shipping", "type": "service", "list_price": 0.0}
        )
        cls.carrier = cls.env["delivery.carrier"].create(
            {
                "name": "Packlink PRO",
                "delivery_type": "packlink_pro",
                "product_id": cls.shipping_product.id,
                "packlink_pro_api": "test-key",
                "prod_environment": True,
            }
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "Synth Kit",
                "type": "consu",
                "list_price": 100.0,
                "weight": 1.5,
                "hs_code": "92099400",
            }
        )
        cls.customer_us = cls.env["res.partner"].create(
            {
                "name": "Leslie",
                "street": "1 Main St",
                "city": "Redmond",
                "zip": "98052",
                "country_id": cls.env.ref("base.us").id,
                "phone": "123456789",
                "email": "leslie@example.com",
            }
        )
        cls.customer_es = cls.env["res.partner"].create(
            {
                "name": "Joan Garcia Puig",
                "street": "Carrer Nou 2",
                "city": "Barcelona",
                "zip": "08001",
                "country_id": cls.env.ref("base.es").id,
            }
        )

    def _create_order(self, partner, product=None):
        order = self.env["sale.order"].create(
            {
                "partner_id": partner.id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": (product or self.product).id,
                            "product_uom_qty": 1,
                        },
                    )
                ],
            }
        )
        order.set_delivery_line(self.carrier, 20.0)
        order.packlink_pro_service_selected_id = 123
        order.action_confirm()
        return order

    def _api_mock(self, calls, customs_union=False):
        """Route the mocked requests by URL and record them in ``calls``."""

        def post(url, headers=None, json=None, timeout=None):
            calls.append(("POST", url, json))
            if url.endswith("/pro/services"):
                return FakeResponse(
                    [
                        {
                            "id": 1,
                            "carrier_name": "Expensive",
                            "price": {"base_price": 30.0},
                            "dropoff": False,
                            "delivery_to_parcelshop": False,
                            "customs_required": False,
                        },
                        {
                            "id": 2,
                            "carrier_name": "Cheap",
                            "price": {"base_price": 10.0},
                            "dropoff": False,
                            "delivery_to_parcelshop": False,
                            "customs_required": True,
                        },
                        {
                            "id": 3,
                            "carrier_name": "Cheaper drop-off",
                            "price": {"base_price": 5.0},
                            "dropoff": True,
                            "delivery_to_parcelshop": False,
                            "customs_required": False,
                        },
                    ]
                )
            if url.endswith("/customs-unions/search-by-postal-code"):
                return FakeResponse({"data": [{"id": 1}] if customs_union else []})
            if url.endswith("/customs-invoices"):
                return FakeResponse({"id": "customs-1"})
            if url.endswith("/v1/shipments"):
                return FakeResponse({"reference": "ES2026PRO0000000001"})
            return FakeResponse({}, 404)

        def get(url, headers=None, timeout=None):
            calls.append(("GET", url, None))
            if url == f"{API}/v1/shipments/ES2026PRO0000000001":
                return FakeResponse(
                    {
                        "price": {"base_price": 12.5},
                        "carrier": "Fedex",
                        "trackings": ["380233286806"],
                        "tracking_url": "https://www.fedex.com/es-es/tracking.html",
                        "customs": {"customs_invoice_id": "customs-1"},
                    }
                )
            if url.endswith("/labels"):
                return FakeResponse(["https://labels.example.com/label.pdf"])
            if url.endswith("/customs-invoices/customs-1/download"):
                return FakeResponse({"url": "https://docs.example.com/customs.pdf"})
            if url.endswith(".pdf"):
                return FakeResponse(content=b"%PDF-1.4 test")
            return FakeResponse({}, 404)

        return post, get

    def _send(self, order, customs_union=False):
        calls = []
        post, get = self._api_mock(calls, customs_union=customs_union)
        with (
            mock.patch(f"{REQUESTS}.post", side_effect=post),
            mock.patch(f"{REQUESTS}.get", side_effect=get),
        ):
            result = self.carrier.packlink_pro_send_shipping(order.picking_ids)
        return result, calls

    def test_split_name(self):
        split = self.carrier._packlink_split_name
        self.assertEqual(split("Leslie"), ("Leslie", "Leslie"))
        self.assertEqual(split("Joan Garcia Puig"), ("Joan", "Garcia Puig"))
        self.assertEqual(split("  Anna "), ("Anna", "Anna"))
        self.assertEqual(split(False), ("", ""))

    def test_rate_shipment(self):
        order = self._create_order(self.customer_us)
        calls = []
        post, get = self._api_mock(calls)
        with mock.patch(f"{REQUESTS}.post", side_effect=post):
            res = self.carrier.packlink_pro_rate_shipment(order)
        self.assertTrue(res["success"])
        self.assertEqual(res["price"], 10.0)
        self.assertEqual(order.packlink_pro_service_selected_id, 2)
        self.assertTrue(order.packlink_pro_customs_required)

    def test_rate_shipment_no_service(self):
        order = self._create_order(self.customer_us)
        with mock.patch(f"{REQUESTS}.post", return_value=FakeResponse([])):
            res = self.carrier.packlink_pro_rate_shipment(order)
        self.assertFalse(res["success"])
        self.assertIn("98052", res["error_message"])

    def test_format_zip(self):
        cases = [
            ("SE", "93195", "931 95"),
            ("SE", "931 95", "931 95"),
            ("GR", "54627", "546 27"),
            ("CZ", "11000", "110 00"),
            ("SK", "81101", "811 01"),
            ("PL", "02495", "02-495"),
            ("PT", "1000001", "1000-001"),
            ("PT", "1000-001", "1000-001"),
            ("NL", "1012ab", "1012 AB"),
            ("GB", "sw1a1aa", "SW1A 1AA"),
            ("IE", "D02X285", "D02 X285"),
            ("MT", "VLT1117", "VLT 1117"),
            ("CA", "K1A0B1", "K1A 0B1"),
            ("JP", "1000001", "100-0001"),
            ("BR", "01001000", "01001-000"),
            ("LV", "LV-1050", "1050"),
            ("LT", "LT-01100", "01100"),
            ("LU", "L-1111", "1111"),
            ("ES", " 43201 ", "43201"),
            ("US", "98052", "98052"),
            ("SE", "ABC", "ABC"),
            ("SE", False, ""),
            (False, "93195", "93195"),
        ]
        for country, zip_code, expected in cases:
            with self.subTest(country=country, zip_code=zip_code):
                self.assertEqual(packlink_format_zip(country, zip_code), expected)

    def test_rate_shipment_formats_zip(self):
        customer_se = self.env["res.partner"].create(
            {
                "name": "Tobias",
                "street": "Storgatan 1",
                "city": "Skelleftea",
                "zip": "93195",
                "country_id": self.env.ref("base.se").id,
            }
        )
        order = self._create_order(customer_se)
        calls = []
        post, _get = self._api_mock(calls)
        with mock.patch(f"{REQUESTS}.post", side_effect=post):
            self.carrier.packlink_pro_rate_shipment(order)
        self.assertEqual(calls[0][2]["to"], {"country": "SE", "zip": "931 95"})

    def test_send_shipping_domestic(self):
        order = self._create_order(self.customer_es)
        result, calls = self._send(order)
        picking = order.picking_ids
        self.assertEqual(result[0]["tracking_number"], "ES2026PRO0000000001")
        self.assertEqual(result[0]["exact_price"], 12.5)
        self.assertEqual(picking.packlink_pro_reference, "ES2026PRO0000000001")
        self.assertFalse(any("customs" in url for _method, url, _data in calls))
        draft = next(data for method, url, data in calls if url.endswith("/shipments"))
        # No hardcoded sender: the company is used by default
        self.assertEqual(draft["from"]["name"], "Test")
        self.assertEqual(draft["from"]["surname"], "Shop")
        self.assertEqual(draft["from"]["company"], self.company.name)
        self.assertEqual(draft["content"], "Synth Kit")
        self.assertEqual(draft["to"]["name"], "Joan")
        self.assertEqual(draft["to"]["surname"], "Garcia Puig")
        self.assertNotIn("customs", draft)

    def test_send_shipping_sender_and_content(self):
        sender = self.env["res.partner"].create(
            {"name": "Anna Puig", "parent_id": self.company.partner_id.id}
        )
        self.carrier.write(
            {"packlink_pro_sender_id": sender.id, "packlink_pro_content": "Synths"}
        )
        order = self._create_order(self.customer_es)
        _result, calls = self._send(order)
        draft = next(data for method, url, data in calls if url.endswith("/shipments"))
        self.assertEqual(draft["from"]["name"], "Anna")
        self.assertEqual(draft["from"]["surname"], "Puig")
        # The contact has no address: the company address is used
        self.assertEqual(draft["from"]["street1"], "Carrer Major 1")
        self.assertEqual(draft["content"], "Synths")

    def test_send_shipping_customs(self):
        order = self._create_order(self.customer_us)
        _result, calls = self._send(order)
        picking = order.picking_ids
        customs = next(
            data for method, url, data in calls if url.endswith("/customs-invoices")
        )
        draft = next(data for method, url, data in calls if url.endswith("/shipments"))
        self.assertTrue(picking.packlink_pro_customs_required)
        self.assertEqual(picking.packlink_pro_customs_invoice_id, "customs-1")
        self.assertEqual(draft["customs"], {"customs_invoice_id": "customs-1"})
        self.assertTrue(draft["has_customs"])
        self.assertEqual(customs["invoice_number"], order.name)
        self.assertEqual(customs["sender"]["vat_number"], "ESA12345674")
        self.assertEqual(customs["receiver"]["full_name"], "Leslie")
        self.assertEqual(customs["shipment_details"]["cost"]["value"], 20.0)
        items = customs["inventory_of_contents"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["tariff_number"], "92099400")
        self.assertEqual(items[0]["item_value"]["value"], 100.0)

    def test_send_shipping_customs_union(self):
        """No customs invoice when the service does not require customs and
        origin and destination share a customs union."""
        order = self._create_order(self.customer_us)
        _result, calls = self._send(order, customs_union=True)
        self.assertFalse(
            any(url.endswith("/customs-invoices") for _m, url, _d in calls)
        )

    def test_kit_is_shipped_as_kit(self):
        if "is_kits" not in self.env["product.product"]._fields:
            self.skipTest("Kits require the mrp module")
        component = self.env["product.product"].create(
            {"name": "Component", "type": "consu", "weight": 0.2}
        )
        kit = self.env["product.product"].create(
            {"name": "Kit", "type": "consu", "list_price": 300.0, "weight": 2.0}
        )
        self.env["mrp.bom"].create(
            {
                "product_tmpl_id": kit.product_tmpl_id.id,
                "type": "phantom",
                "bom_line_ids": [
                    (0, 0, {"product_id": component.id, "product_qty": 3})
                ],
            }
        )
        order = self._create_order(self.customer_us, product=kit)
        # The delivery order contains the components ...
        self.assertIn(component, order.picking_ids.move_ids.product_id)
        _result, calls = self._send(order)
        customs = next(
            data for method, url, data in calls if url.endswith("/customs-invoices")
        )
        draft = next(data for method, url, data in calls if url.endswith("/shipments"))
        # ... but only the kit is shipped and declared
        items = customs["inventory_of_contents"]
        self.assertEqual([item["description"] for item in items], ["Kit"])
        self.assertEqual(draft["content"], "Kit")
        self.assertEqual(
            draft["packages"][0]["length"], self.carrier.packlink_pro_kit_length
        )

    def test_get_label_and_customs(self):
        order = self._create_order(self.customer_us)
        picking = order.picking_ids
        picking.carrier_id = self.carrier
        picking.carrier_tracking_ref = "ES2026PRO0000000001"
        calls = []
        _post, get = self._api_mock(calls)
        with mock.patch(f"{REQUESTS}.get", side_effect=get):
            self.carrier.packlink_pro_get_label(picking)
            self.carrier.packlink_pro_get_customs(picking)
        attachments = self.env["ir.attachment"].search(
            [("res_model", "=", "stock.picking"), ("res_id", "=", picking.id)]
        )
        self.assertEqual(
            sorted(attachments.mapped("name")),
            sorted([f"label-{order.name}.pdf", f"customs-{order.name}.pdf"]),
        )

    def test_customs_not_available(self):
        order = self._create_order(self.customer_us)
        picking = order.picking_ids
        picking.packlink_pro_customs_invoice_id = "not-paid"
        with (
            mock.patch(f"{REQUESTS}.get", return_value=FakeResponse({}, 404)),
            self.assertRaises(UserError),
        ):
            self.carrier.packlink_pro_get_customs(picking)

    def test_tracking_link(self):
        order = self._create_order(self.customer_us)
        picking = order.picking_ids
        picking.packlink_pro_reference = "ES2026PRO0000000001"
        calls = []
        _post, get = self._api_mock(calls)
        with mock.patch(f"{REQUESTS}.get", side_effect=get):
            url = self.carrier.packlink_pro_get_tracking_link(picking)
        self.assertEqual(url, "https://www.fedex.com/fedextrack/?trknbr=380233286806")

    def test_api_error(self):
        with (
            mock.patch(
                f"{REQUESTS}.get",
                return_value=FakeResponse({"messages": "Unauthorized"}, 401),
            ),
            self.assertRaises(UserError),
        ):
            self.carrier.packlink_pro_get_tracking_link(self.env["stock.picking"])

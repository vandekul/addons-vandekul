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
        post, _get = self._api_mock([])
        with mock.patch(f"{REQUESTS}.post", side_effect=post):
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
        # Rating does not write on the order (parallel website requests)
        self.assertEqual(order.packlink_pro_service_selected_id, 123)

    def test_set_delivery_line_stores_service(self):
        order = self._create_order(self.customer_us)
        order.write(
            {
                "packlink_pro_service_selected_id": 0,
                "packlink_pro_customs_required": False,
            }
        )
        post, _get = self._api_mock([])
        with mock.patch(f"{REQUESTS}.post", side_effect=post):
            order.set_delivery_line(self.carrier, 10.0)
        self.assertEqual(order.packlink_pro_service_selected_id, 2)
        self.assertEqual(order.packlink_pro_service_selected, "Cheap")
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
        order.packlink_pro_customs_required = False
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

    def _create_kit(self, weight):
        component = self.env["product.product"].create(
            {"name": "Component", "type": "consu", "weight": 0.2}
        )
        kit = self.env["product.product"].create(
            {"name": "Kit", "type": "consu", "list_price": 300.0, "weight": weight}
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
        return kit

    def test_package_weight_kits(self):
        if "is_kits" not in self.env["product.product"]._fields:
            self.skipTest("Kits require the mrp module")
        carrier = self.carrier
        # Kit heavier than its box: the real weight of the kit product is used,
        # not the weight of its components (3 x 0.2)
        order = self._create_order(self.customer_us, product=self._create_kit(3.0))
        self.assertEqual(carrier._prepare_order_package(order), (30, 27, 14, 3.0))
        # Two light kits and an accessory: boxes are stacked and the volumetric
        # weight (30 x 54 x 14 / 5000 = 4.536) is greater than 2 x 1.7 + 0.17
        accessory = self.env["product.product"].create(
            {"name": "Display", "type": "consu", "weight": 0.17}
        )
        order = self._create_order(self.customer_us, product=self._create_kit(1.7))
        order.order_line.filtered(lambda line: not line.is_delivery).product_uom_qty = 2
        order.order_line = [(0, 0, {"product_id": accessory.id, "product_uom_qty": 1})]
        self.assertEqual(carrier._prepare_order_package(order), (30, 54, 14, 4.536))

    def test_same_weight_for_rate_and_shipment(self):
        order = self._create_order(self.customer_us)
        order.order_line.filtered(lambda line: not line.is_delivery).product_uom_qty = 3
        calls = []
        post, _get = self._api_mock(calls)
        with mock.patch(f"{REQUESTS}.post", side_effect=post):
            self.carrier.packlink_pro_rate_shipment(order)
        rate_weight = calls[0][2]["packages"][0]["weight"]
        _result, calls = self._send(order)
        draft = next(data for method, url, data in calls if url.endswith("/shipments"))
        self.assertEqual(rate_weight, 4.5)
        self.assertEqual(draft["packages"][0]["weight"], rate_weight)
        self.assertEqual(order.picking_ids.packlink_pro_weight, rate_weight)
        self.assertEqual(order.packlink_pro_weight, rate_weight)

    def test_declared_values_with_discounts(self):
        """Declared values exclude shipping, include line discounts and spread
        the discount lines over the shipped products."""
        other = self.env["product.product"].create(
            {"name": "Keypad", "type": "consu", "list_price": 50.0, "weight": 0.1}
        )
        discount_product = self.env["product.product"].create(
            {"name": "Coupon", "type": "service", "list_price": 0.0}
        )
        order = self._create_order(self.customer_us)
        order.order_line.filtered(lambda line: not line.is_delivery).write(
            {
                "product_uom_qty": 2,
                "price_unit": 100.0,
                "discount": 10.0,
                "tax_id": False,
            }
        )
        order.order_line = [
            (0, 0, {"product_id": other.id, "price_unit": 50.0, "tax_id": False}),
            (
                0,
                0,
                {
                    "product_id": discount_product.id,
                    "price_unit": -23.0,
                    "tax_id": False,
                },
            ),
        ]
        order.order_line.filtered("is_delivery").write(
            {"price_unit": 20.0, "tax_id": False}
        )
        carrier = self.carrier
        # 2 x 90 + 50 = 230 - 23 of coupon (10%) = 207, shipping not included
        self.assertEqual(carrier._packlink_content_value(order), 207.0)
        self.assertEqual(carrier._packlink_shipping_cost(order), 20.0)
        items = carrier._packlink_customs_items(order, 1.0)
        values = {item["description"]: item["item_value"]["value"] for item in items}
        self.assertEqual(values, {"Synth Kit": 81.0, "Keypad": 45.0})
        self.assertNotIn("Coupon", values)
        draft = carrier._prepare_vals_create_draft(order, order.picking_ids, 1.0)
        self.assertEqual(draft["contentvalue"], 207.0)

    def test_free_item_customs_value(self):
        """A free item is declared at its price with no commercial value."""
        order = self._create_order(self.customer_us)
        order.order_line.filtered(lambda line: not line.is_delivery).write(
            {"price_unit": 80.0, "discount": 100.0}
        )
        carrier = self.carrier
        self.assertEqual(carrier._packlink_content_value(order), 0.0)
        items = carrier._packlink_customs_items(order, 1.0)
        self.assertEqual(items[0]["item_value"]["value"], 80.0)
        self.assertEqual(items[0]["description"], "Synth Kit - No commercial value")

    def test_update_from_packlink(self):
        """The Packlink PRO data of a delivery order is rewritten from the
        shipment of its tracking reference, even without a carrier yet."""
        order = self._create_order(self.customer_us)
        picking = order.picking_ids
        picking.write({"carrier_id": False, "carrier_tracking_ref": " ES2026PRO1 "})
        details = {
            "packlink_reference": "ES2026PRO1",
            "source": order.name,
            "state": "IN_TRANSIT",
            "carrier": "Fedex",
            "service": "Regional Economy",
            "service_id": "23391",
            "packages": [
                {"length": 30.0, "height": 27.0, "width": 14.0, "weight": 2.268}
            ],
            "price": {"base_price": 19.79},
            "currency": "EUR",
            "has_customs": True,
            "customs": {"customs_invoice_id": "customs-9"},
            "trackings": ["380233286806"],
            "estimated_delivery_date": "2026/04/10",
        }
        with mock.patch(f"{REQUESTS}.get", return_value=FakeResponse(details)) as get:
            picking.packlink_pro_update_from_packlink()
        self.assertEqual(get.call_args.kwargs["url"], f"{API}/v1/shipments/ES2026PRO1")
        self.assertEqual(picking.carrier_id, self.carrier)
        self.assertEqual(picking.carrier_tracking_ref, "ES2026PRO1")
        self.assertEqual(picking.packlink_pro_reference, "ES2026PRO1")
        self.assertEqual(
            picking.packlink_pro_service_selected, "Fedex Regional Economy"
        )
        self.assertEqual(picking.packlink_pro_service_selected_id, 23391)
        self.assertEqual(picking.packlink_pro_weight, 2.268)
        self.assertEqual(picking.packlink_pro_height, 27.0)
        self.assertEqual(picking.carrier_price, 19.79)
        self.assertTrue(picking.packlink_pro_customs_required)
        self.assertEqual(picking.packlink_pro_customs_invoice_id, "customs-9")
        self.assertIn("IN_TRANSIT", picking.message_ids[0].body)
        # A shipment of another order is applied but flagged
        details["source"] = "SO999"
        with mock.patch(f"{REQUESTS}.get", return_value=FakeResponse(details)):
            picking.packlink_pro_update_from_packlink()
        self.assertIn("SO999", picking.message_ids[0].body)

    def test_update_from_packlink_without_reference(self):
        picking = self._create_order(self.customer_us).picking_ids
        picking.carrier_tracking_ref = False
        with self.assertRaises(UserError):
            picking.packlink_pro_update_from_packlink()

    def test_new_draft(self):
        """A new draft is always a draft, replaces the shipment data of the
        delivery order and keeps the previous data in the chatter."""
        self.carrier.packlink_pro_draft = False
        order = self._create_order(self.customer_us)
        picking = order.picking_ids
        picking.write(
            {
                "carrier_id": self.carrier.id,
                "carrier_tracking_ref": "ES2026PROOLD",
                "packlink_pro_reference": "ES2026PROOLD",
                "carrier_price": 99.0,
            }
        )
        picking._action_done()
        old_docs = self._attach_documents(picking)
        calls = []
        post, get = self._api_mock(calls)
        with (
            mock.patch(f"{REQUESTS}.post", side_effect=post),
            mock.patch(f"{REQUESTS}.get", side_effect=get),
        ):
            picking.packlink_pro_new_draft()
        self.assertFalse(old_docs.exists())
        urls = [url for _method, url, _data in calls]
        self.assertIn(f"{API}/v1/shipments", urls)
        self.assertNotIn(f"{API}/v1/orders", urls)
        self.assertEqual(picking.carrier_tracking_ref, "ES2026PRO0000000001")
        self.assertEqual(picking.packlink_pro_reference, "ES2026PRO0000000001")
        self.assertEqual(picking.carrier_price, 12.5)
        self.assertEqual(order.packlink_pro_service_selected_id, 2)
        body = picking.message_ids[0].body
        self.assertIn("ES2026PROOLD", body)
        self.assertIn("ES2026PRO0000000001", body)
        self.assertIn("99.0", body)
        self.assertIn("label-old.pdf", body)

    def _attach_documents(self, picking):
        return self.env["ir.attachment"].create(
            [
                {
                    "name": name,
                    "res_model": picking._name,
                    "res_id": picking.id,
                    "raw": b"%PDF-1.4",
                }
                for name in ("label-old.pdf", "customs-old.pdf")
            ]
        )

    def _draft_picking(self, state):
        order = self._create_order(self.customer_us)
        picking = order.picking_ids
        picking.write(
            {
                "carrier_id": self.carrier.id,
                "carrier_tracking_ref": "ES2026PRODRAFT",
                "packlink_pro_reference": "ES2026PRODRAFT",
                "packlink_pro_service_selected": "Fedex Economy",
                "packlink_pro_service_selected_id": 7,
                "packlink_pro_weight": 2.0,
                "packlink_pro_customs_invoice_id": "customs-1",
                "carrier_price": 19.0,
            }
        )
        details = FakeResponse({"state": state})
        return picking, details

    def test_delete_draft(self):
        """Deleting a draft deletes it in Packlink PRO and removes its data and
        documents from the delivery order, keeping them in the chatter."""
        picking, details = self._draft_picking("AWAITING_COMPLETION")
        docs = self._attach_documents(picking)
        deleted = FakeResponse(
            {"shipments": [{"status": "OK", "reference": "ES2026PRODRAFT"}]}
        )
        with (
            mock.patch(f"{REQUESTS}.get", return_value=details),
            mock.patch(f"{REQUESTS}.delete", return_value=deleted) as delete,
        ):
            picking.packlink_pro_delete_draft()
        self.assertEqual(
            delete.call_args.kwargs["url"], f"{API}/v1/shipments/ES2026PRODRAFT"
        )
        self.assertFalse(docs.exists())
        self.assertFalse(picking.carrier_tracking_ref)
        self.assertFalse(picking.packlink_pro_reference)
        self.assertFalse(picking.packlink_pro_service_selected_id)
        self.assertFalse(picking.packlink_pro_customs_invoice_id)
        self.assertEqual(picking.carrier_price, 0.0)
        self.assertEqual(picking.carrier_id, self.carrier)
        body = picking.message_ids[0].body
        self.assertIn("ES2026PRODRAFT", body)
        self.assertIn("Fedex Economy", body)
        self.assertIn("19.0", body)
        self.assertIn("customs-old.pdf", body)

    def test_delete_draft_missing(self):
        """A draft already deleted in Packlink PRO is only removed in Odoo."""
        picking, _details = self._draft_picking("AWAITING_COMPLETION")
        with (
            mock.patch(f"{REQUESTS}.get", return_value=FakeResponse({}, 404)),
            mock.patch(f"{REQUESTS}.delete") as delete,
        ):
            picking.packlink_pro_delete_draft()
        delete.assert_not_called()
        self.assertFalse(picking.carrier_tracking_ref)
        self.assertIn("no longer exists", picking.message_ids[0].body)

    def test_delete_draft_not_draft(self):
        """A paid shipment is not deleted."""
        picking, details = self._draft_picking("IN_TRANSIT")
        with (
            mock.patch(f"{REQUESTS}.get", return_value=details),
            mock.patch(f"{REQUESTS}.delete") as delete,
            self.assertRaises(UserError),
        ):
            picking.packlink_pro_delete_draft()
        delete.assert_not_called()
        self.assertEqual(picking.carrier_tracking_ref, "ES2026PRODRAFT")

    def test_delete_draft_refused(self):
        """A deletion refused by Packlink PRO keeps the delivery order data."""
        picking, details = self._draft_picking("AWAITING_COMPLETION")
        refused = FakeResponse(
            {"status": "KO", "shipments": [{"status": "KO", "message": "Nope"}]}
        )
        with (
            mock.patch(f"{REQUESTS}.get", return_value=details),
            mock.patch(f"{REQUESTS}.delete", return_value=refused),
            self.assertRaisesRegex(UserError, "Nope"),
        ):
            picking.packlink_pro_delete_draft()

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

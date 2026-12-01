# Copyright 2026 Vandekul (<https://github.com/vandekul>)

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSendcloudCountryPrice(TransactionCase):
    def _price(self, country):
        return self.env["delivery.carrier"]._sendcloud_country_price(country)

    def test_price_present(self):
        country = {
            "price": 14.1,
            "price_breakdown": [
                {"type": "price_without_insurance", "label": "Label", "value": 12.85},
                {"type": "seasonal", "label": "Seasonal surcharge", "value": 0.75},
            ],
        }
        self.assertEqual(self._price(country), 14.1)

    def test_price_zero_is_kept(self):
        country = {"price": 0, "price_breakdown": [{"value": 5.0}]}
        self.assertEqual(self._price(country), 0.0)

    def test_price_none_uses_breakdown_sum(self):
        # Resposta real de Sendcloud: price = suma de price_breakdown
        country = {
            "price": None,
            "price_breakdown": [
                {"type": "price_without_insurance", "label": "Label", "value": 12.85},
                {"type": "seasonal", "label": "Seasonal surcharge", "value": 0.75},
                {"type": "service_fee", "label": "Service-fee surcharge", "value": 0.5},
            ],
        }
        self.assertAlmostEqual(self._price(country), 14.1)

    def test_price_none_without_breakdown(self):
        # Cas del cassette shipping_methods de delivery_sendcloud_oca
        self.assertEqual(self._price({"price": None, "iso_2": "ES"}), 0.0)
        self.assertEqual(self._price({"price": None, "price_breakdown": []}), 0.0)
        self.assertEqual(self._price({"price": None, "price_breakdown": None}), 0.0)
        self.assertEqual(self._price({"iso_2": "ES"}), 0.0)

    def test_price_none_breakdown_value_none(self):
        country = {"price": None, "price_breakdown": [{"value": None}, {"value": 2.5}]}
        self.assertEqual(self._price(country), 2.5)

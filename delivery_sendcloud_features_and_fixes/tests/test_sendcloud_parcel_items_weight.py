# Copyright 2026 Vandekul (<https://github.com/vandekul>)

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSendcloudParcelItemsWeight(TransactionCase):
    def _fit(self, parcel_weight, items):
        vals = {
            "order_number": "SO-TEST",
            "weight": parcel_weight,
            "parcel_items": [{"weight": w, "quantity": q} for w, q in items],
        }
        self.env["stock.picking"]._sendcloud_fit_items_to_parcel_weight(vals)
        return [i["weight"] for i in vals["parcel_items"]]

    def _total(self, weights, items):
        return round(sum(w * q for w, (_old, q) in zip(weights, items)), 3)

    def test_items_lighter_than_parcel_unchanged(self):
        # Pes real 0.32 i paquet facturable (volumètric) 0.60
        items = [(0.03, 1), (0.29, 1)]
        self.assertEqual(self._fit(0.60, items), [0.03, 0.29])

    def test_items_equal_to_parcel_unchanged(self):
        items = [(0.03, 1), (0.29, 1)]
        self.assertEqual(self._fit(0.32, items), [0.03, 0.29])

    def test_rounding_excess_taken_from_heaviest(self):
        # Pesos arrodonits a 2 decimals: 3 x 0.02 = 0.06 > paquet 0.05
        items = [(0.02, 3), (0.5, 1)]
        weights = self._fit(0.55, items)
        self.assertEqual(weights, [0.02, 0.49])
        self.assertLessEqual(self._total(weights, items), 0.55)

    def test_excess_spread_over_quantity(self):
        items = [(0.02, 3)]
        weights = self._fit(0.05, items)
        self.assertLessEqual(self._total(weights, items), 0.05)
        self.assertGreater(weights[0], 0)

    def test_excess_larger_than_heaviest_item(self):
        items = [(0.3, 1), (0.25, 1)]
        weights = self._fit(0.1, items)
        self.assertLessEqual(self._total(weights, items), 0.1)
        self.assertTrue(all(w > 0 for w in weights))

    def test_no_items(self):
        vals = {"weight": 0.5, "parcel_items": []}
        self.env["stock.picking"]._sendcloud_fit_items_to_parcel_weight(vals)
        self.assertEqual(vals["parcel_items"], [])

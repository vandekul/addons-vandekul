# Copyright 2024 Susanna Fort (https://github.com/vandekul)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
{
    "name": "Delivery Packlink PRO",
    "summary": "Delivery Carrier implementation for Packlink PRO using their API",
    "version": "18.0.1.1.0",
    "category": "Inventory/Delivery",
    "website": "https://github.com/OCA/delivery-carrier",
    "author": "Susanna Fort, Odoo Community Association (OCA)",
    "maintainers": ["vandekul"],
    "license": "AGPL-3",
    "development_status": "Beta",
    "application": False,
    "installable": True,
    "depends": ["stock_delivery", "sale", "product_dimension"],
    "external_dependencies": {"python": ["openupgradelib"]},
    "data": [
        "views/delivery_carrier_view.xml",
        "views/sale_order_view.xml",
        "views/stock_picking_views.xml",
    ],
}

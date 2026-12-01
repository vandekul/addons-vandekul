# Copyright 2023 Vandekul (<https://github.com/vandekul>)

{
    "name": "Sendcloud Shipping Sending KIT products",
    "summary": "Sendcloud: KIT products as a single item, volumetric weight and fixes",
    "images": ["static/description/bitmap1.png"],
    "category": "Operations/Inventory/Delivery",
    "version": "18.0.1.2.1",
    "author": "Vandekul",
    "license": "GPL-3",
    "website": "https://github.com/vandekul",
    "depends": ["delivery_sendcloud_oca", "product_dimension", "mrp"],
    "data": [
        "views/sendcloud_integration_view.xml",
        "views/sale_order_view.xml",
        "views/product_view.xml",
    ],
}

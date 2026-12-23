==============================
Zynthian SEO - Product JSON-LD
==============================

Adds the structured data (schema.org ``Product`` in JSON-LD) that Google needs to
show price and stock in rich results and in Google Merchant Center, and which
Odoo 18 does not generate: ``sku``, ``brand`` and ``availability``.

Odoo 18 only emits ``name``, ``url``, ``image``, ``description``, ``price``,
``priceCurrency`` and ``listPrice`` as microdata. Neither ``website_sale`` nor
``website_sale_stock`` add the rest.

What it does
============

On every product page (``/shop/<product>``) it adds one
``<script type="application/ld+json">`` block with:

* ``name``, ``url``, ``image`` and ``description`` (the eCommerce description as plain
  text, up to 5000 characters; the sales description if the former is empty).
* ``brand``: parameter ``zynthian_seo_jsonld.brand`` (default ``Zynthian``; if the
  parameter is empty, the website name).
* ``sku`` and ``mpn``: *Internal Reference* of the selected variant (or of the
  template if the variant has none).
* ``gtin``: *Barcode* of the variant, **only** if it is a valid GTIN (8, 12, 13 or
  14 digits). Anything else (for example a text) is ignored so it does not become
  an error in Google.
* ``offers``: current price of the selected combination, currency, ``NewCondition``
  and ``availability``:

  ====================================================  ===========
  Product                                               availability
  ====================================================  ===========
  Not storable (service, consumable without tracking)   InStock
  Storable with free quantity > 0                       InStock
  Storable, no free quantity, "sell when out of stock"  BackOrder
  Storable, no free quantity, cannot be sold            OutOfStock
  ====================================================  ===========

  The ``offers`` block is not generated when Odoo prevents the sale of products
  with a zero price.

The microdata that Odoo adds to the product page (``itemscope`` of the page
``<div id="wrap">``) is removed, so Google sees a single ``Product`` and not two.
The listing pages (``/shop``, categories) keep their microdata.

Configuration
=============

* Brand: *Settings > Technical > System Parameters*, key
  ``zynthian_seo_jsonld.brand``.
* Fill the *Internal Reference* of every variant (and, if you have it, the
  *Barcode* with a real EAN/UPC), because ``sku`` and ``gtin`` come from there.

Validation
==========

* Page source: search for ``application/ld+json``.
* Google *Rich Results Test* with the public URL of a product.
* Google Search Console > Enhancements > Product snippets / Merchant listings.

Depends on ``website_sale`` and ``website_sale_stock``.

Credits
=======

Author: Vandekul. License LGPL-3.

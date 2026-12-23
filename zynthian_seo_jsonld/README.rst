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

Google Merchant Center feed
===========================

``/google-merchant.xml`` is a public product feed (RSS 2.0 with the ``g:`` namespace) with
**one item per variant** of every published product:

* ``g:id``: the Internal Reference of the variant (``<template>-<variant>`` if it has none).
* ``g:item_group_id``: ``T<template id>``, so Google groups the variants of a product.
* ``g:title`` (with the variant values), ``g:description``, ``g:link`` (with
  ``#attribute_values=...`` so the customer lands on the variant), ``g:image_link`` (image of
  the variant), ``g:availability``, ``g:price`` (and ``g:sale_price`` if discounted, same
  price as the page, taxes included), ``g:brand``, ``g:mpn``, ``g:gtin`` (valid only),
  ``g:identifier_exists`` (``no`` when there is no SKU), ``g:shipping_weight`` and
  ``g:product_type``.
* ``g:google_product_category`` if the parameter ``zynthian_seo_jsonld.google_category`` is set.

* ``g:shipping`` (country, service and price) for each country of the parameter
  ``zynthian_seo_jsonld.shipping_countries`` (ISO codes separated by spaces). The price is the
  cheapest **published Sendcloud method** (not a return) of that country whose weight range
  holds the weight of the variant, plus the tax of the shipping product mapped by the fiscal
  position of the country, as the checkout quotes it. Countries without a published Sendcloud
  method (Switzerland and the United Kingdom) are priced with the **Packlink PRO** quote of
  the variant to a representative postal code (parameter ``zynthian_seo_jsonld.packlink_zips``,
  ``CH:3011,GB:SW1A 1AA``), with the package rules of ``delivery_packlink``. A country with no
  price gets no ``g:shipping`` (no price is invented). The Sendcloud table is cached for one
  hour and the Packlink quotes for 24 hours.

Returns are **not** in the feed: they are set in the Merchant Center account (30 days from
reception, at the customer's expense, product price only). In Merchant Center: *Products > Feeds > Add feed >
Scheduled fetch* with the URL of the feed.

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

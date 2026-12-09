=======================================
Sendcloud Shipping Sending KIT products
=======================================

This module extends ``delivery_sendcloud_oca`` to ship KIT products (bills of
materials of type *Kit*) correctly with Sendcloud:

- **Weight of a KIT**: the real weight of a KIT is the greater of the weight
  of the KIT product and the sum of the weights of its components (from its
  bill of materials, nested KITs included).
- **Billable weight**: the weight of a sale order is the greater of its real
  weight and its volumetric weight (length × width × height / 5000, with the
  dimensions converted to cm, from the OCA module ``product_dimension``). This weight is
  used to choose the Sendcloud shipping method (weight band) on the website
  checkout and in the backend, and as the weight of the parcel.
- **Same weight everywhere**: the website checkout, the backend and the
  parcel sent to Sendcloud use the same billable weight.
- **KIT as a single item**: when *Kit Product* is enabled in the Sendcloud
  integration, each KIT is sent to Sendcloud as one parcel item (the KIT
  product, its quantity, its billable weight and its price) instead of the
  list of its components. The other products of the delivery are sent as
  usual.
- **Price of the components**: when *Kit Product* is disabled, the components
  are sent one by one and the price of the KIT is split among them in
  proportion to their cost, so the declared value matches the sale order.
- **Shipping methods on the website**: the available methods are sorted from
  the cheapest to the most expensive, and *Number of options to be shown*
  limits how many Sendcloud methods are offered.
- **Checks on the dimensions**: the length, width and height cannot be
  negative, must be filled in all three (or none) and need a unit of measure.
  A warning is shown when a dimension is longer than 200 cm or shorter than
  0.5 cm, when the product has dimensions but no weight, or when the
  volumetric weight is more than 20 times the weight (usually a wrong unit
  of measure).
- **Update weight from BoM**: a button next to the weight of the product
  (and an action in the product lists) sets the weight of a product as the
  sum of the weights of the components of its bill of materials.
- Fixes in the synchronisation of the Sendcloud shipping methods and their
  prices per country.

**Table of contents**

.. contents::
   :local:

Configuration
=============

1.  Go to *Sendcloud > Configuration > Integrations* and open your active
    integration:

    - Enable *Kit Product* to send each KIT as a single parcel item.
    - Set *Number of options to be shown* to limit the Sendcloud shipping
      methods offered on the website checkout (0 shows all of them).

2.  For each KIT product (and for any product sent with Sendcloud):

    - Fill in the *Weight* of the whole KIT, or click *Update from BoM*
      next to the weight to compute it from its components. The weight of
      the components has to be filled in.
    - Fill in the *Length*, *Width* and *Height* and their unit of measure
      (fields of the ``product_dimension`` module), used to compute the
      volumetric weight. The dimensions are converted to cm, and new products
      use cm by default.
    - Fill in the *HS Code* and the *Country of Origin* of the KIT product:
      they are the ones declared for shipments outside the EU when the KIT is
      sent as a single item.

Usage
=====

1.  On the website checkout (or with *Add shipping* on a sale order), only
    the Sendcloud shipping methods whose weight band contains the billable
    weight of the order are offered. The billable weight is shown on the
    sale order (*Sendcloud order weight*).
2.  When the delivery order is sent to Sendcloud:

    - with *Kit Product* enabled, each KIT is one parcel item with the
      quantity sold, its real weight per unit and its price per unit
      (without taxes and with the discount of the sale order line);
    - with *Kit Product* disabled, each component is one parcel item, with the
      proportional part of the KIT price;
    - the parcel weight is the billable weight of the order (the one the
      customer paid for), and the parcel items declare the real weight.
      Sendcloud rejects a parcel whose items weigh more than the parcel, so
      if rounding makes them heavier, the difference is taken off the
      heaviest items.

3.  To compute the weight of products from their bill of materials, click
    *Update from BoM* next to the weight in the product form, or select
    several products in the list and use *Actions > Update weight from BoM*.
    The weight is replaced by the sum of the weights of the components; the
    shipments still use the greater of this weight and the KIT weight.

Known issues / Roadmap
======================

- *Update from BoM* replaces the weight of the product; it is not updated
  automatically when the components or their weights change.
- The volumetric weight uses the 5000 divisor (UPS); carriers with another
  divisor are not taken into account.
- The checks on the dimensions only apply when a product is saved: existing
  products are not checked until they are modified.
- The parcel weight is the billable weight of the whole sale order, also for
  partial deliveries and for each package of a multi-collo shipment.
- The quantity of a KIT item is the quantity of the sale order line, also for
  partial deliveries.

Credits
=======

Authors
-------

- Vandekul

Contributors
------------

- Susanna Fort (https://github.com/vandekul)

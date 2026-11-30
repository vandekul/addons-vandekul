This module extends `delivery_sendcloud_oca` to ship KIT products (bills of
materials of type *Kit*) correctly with Sendcloud:

- **Weight of a KIT**: the real weight of a KIT is the greater of the weight
  of the KIT product and the sum of the weights of its components (from its
  bill of materials, nested KITs included).
- **Billable weight**: the weight of a sale order is the greater of its real
  weight and its volumetric weight (length × width × height / 5000, with the
  dimensions converted to cm, from the OCA module `product_dimension`). This weight is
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

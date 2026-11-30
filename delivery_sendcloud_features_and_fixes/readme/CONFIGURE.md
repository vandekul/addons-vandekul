1.  Go to *Sendcloud \> Configuration \> Integrations* and open your active
    integration:
    - Enable *Kit Product* to send each KIT as a single parcel item.
    - Set *Number of options to be shown* to limit the Sendcloud shipping
      methods offered on the website checkout (0 shows all of them).
2.  For each KIT product (and for any product sent with Sendcloud):
    - Fill in the *Weight* of the whole KIT, or click *Update from BoM*
      next to the weight to compute it from its components. The weight of
      the components has to be filled in.
    - Fill in the *Length*, *Width* and *Height* and their unit of measure
      (fields of the `product_dimension` module), used to compute the
      volumetric weight. The dimensions are converted to cm, and new products
      use cm by default.
    - Fill in the *HS Code* and the *Country of Origin* of the KIT product:
      they are the ones declared for shipments outside the EU when the KIT is
      sent as a single item.

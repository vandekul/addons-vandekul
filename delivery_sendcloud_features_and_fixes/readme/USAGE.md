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
    several products in the list and use *Actions \> Update weight from BoM*.
    The weight is replaced by the sum of the weights of the components; the
    shipments still use the greater of this weight and the KIT weight.

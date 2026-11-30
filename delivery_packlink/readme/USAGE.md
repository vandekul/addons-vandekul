## Rating

On a sale order with a Packlink PRO shipping method, the cheapest service
for the destination that matches the drop-off and parcel shop options is
selected and its price is used.

## Package

The package is built from the sale order lines:

- If any product is a kit (a product with a *Kit* bill of materials, which
  requires the *Manufacturing* app), the kit box dimensions are used.
- If any product has a height, the products are stacked in a box with the kit
  length and width, adding the accessories box height once for the products
  without height.
- Otherwise the envelope dimensions are used.

The weight is the highest of the products weight and the volumetric weight.

Kits are shipped and declared at customs as the kit product, never as its
components.

## Shipping

When the delivery order is validated, the shipment is created in Packlink PRO
and its reference is stored as tracking reference. When customs are needed,
a customs invoice is created first with one line per shipped product and
linked to the shipment.

## Documents

- *Packlink PRO Label* downloads the shipping label of the shipment.
- *Packlink PRO Customs* downloads the customs invoice.

Both documents are only available once the shipment is paid in Packlink PRO,
and labels of old shipments are deleted by the carrier after some time.

## Tracking

The *Tracking* button opens the carrier tracking page with the tracking number
for FedEx, UPS, DHL, TNT, GLS, SEUR and Correos, and the carrier generic
tracking page otherwise.

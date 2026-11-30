This module integrates the [Packlink PRO](https://pro.packlink.es) API with
Odoo as a delivery carrier:

- Rate shipments with the cheapest Packlink PRO service for the destination.
- Create the shipment in Packlink PRO when the delivery order is validated,
  either as a draft (to be reviewed and paid in Packlink PRO) or as an order.
- Create the customs invoice automatically for destinations outside a customs
  union (for example, Spain to the United States or the United Kingdom).
- Download the shipping label and the customs invoice as attachments of the
  delivery order.
- Open the carrier tracking page with the tracking number.

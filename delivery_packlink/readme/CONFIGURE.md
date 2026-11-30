1.  Generate an API key in Packlink PRO (*Settings \> Packlink PRO API key*).
2.  Go to *Inventory \> Configuration \> Delivery \> Shipping Methods* and
    create a new one with *Packlink PRO* as provider.
3.  In the *Packlink PRO Configuration* tab:
    - Fill in the API key.
    - Set *Create as draft* to create drafts instead of paid orders.
    - Optionally set the *Sender contact*: its name is sent as the sender
      (Packlink PRO requires a person name and surname). When empty, the
      company is used.
    - Optionally set the *Shipment content*. When empty, the names of the
      shipped products are used.
    - Adjust the package dimensions and the volumetric coefficient.
    - In *Customs*, set the reason for export, the sender and receiver types,
      the EORI number and a default HS code for the products without one.
4.  Set the *HS Code* and *Country of Origin* of the products, used in the
    customs invoice.
5.  Use the *Production* environment: the API keys of Packlink PRO production
    accounts are not valid in the Packlink sandbox.

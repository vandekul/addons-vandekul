# Copyright 2024 Susanna Fort (https://github.com/vandekul)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
from openupgradelib import openupgrade

_field_renames = [
    ("delivery.carrier", "delivery_carrier", "draft", "packlink_pro_draft"),
    ("delivery.carrier", "delivery_carrier", "dropoff", "packlink_pro_dropoff"),
    (
        "delivery.carrier",
        "delivery_carrier",
        "delivery_to_parcelshop",
        "packlink_pro_delivery_to_parcelshop",
    ),
    (
        "delivery.carrier",
        "delivery_carrier",
        "package_kit_length",
        "packlink_pro_kit_length",
    ),
    (
        "delivery.carrier",
        "delivery_carrier",
        "package_kit_height",
        "packlink_pro_kit_height",
    ),
    (
        "delivery.carrier",
        "delivery_carrier",
        "package_kit_width",
        "packlink_pro_kit_width",
    ),
    (
        "delivery.carrier",
        "delivery_carrier",
        "envelope_length",
        "packlink_pro_envelope_length",
    ),
    (
        "delivery.carrier",
        "delivery_carrier",
        "envelope_height",
        "packlink_pro_envelope_height",
    ),
    (
        "delivery.carrier",
        "delivery_carrier",
        "envelope_width",
        "packlink_pro_envelope_width",
    ),
    (
        "delivery.carrier",
        "delivery_carrier",
        "package_coeficient",
        "packlink_pro_volumetric_coefficient",
    ),
]


@openupgrade.migrate()
def migrate(env, version):
    renames = [
        rename
        for rename in _field_renames
        if openupgrade.column_exists(env.cr, rename[1], rename[2])
    ]
    openupgrade.rename_fields(env, renames)

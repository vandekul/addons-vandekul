# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Zynthian Theme",
    "description": "Zynthian Theme - replicates the look & feel of zynthian.org (Grav CMS 'hola' theme)",
    "category": "Theme/Retail",
    "summary": "Zynthian, Open Music Instrument, Synthesizer, Audio, DIY, Kits, eCommerce",
    "sequence": 300,
    "version": "18.0.1.5.1",
    "author": "Vandekul",
    "website": "https://github.com/vandekul",
    "license": "LGPL-3",
    "depends": ["theme_common", "website_sale", "website_product_snippets_ucs"],
    "data": [
        "data/generate_primary_template.xml",
        "data/ir_asset.xml",
        "views/images.xml",
        "views/footer.xml",
        "views/customizations.xml",
        "views/snippets/s_zyn_home.xml",
        "views/pages/home_hardware.xml",
    ],
    "images": [
        "static/description/icon.png",
    ],
    "images_preview_theme": {
        "website.s_cover_default_image": "/theme_zynthian/static/src/img/snippets/s_cover.jpg",
        "website.s_text_image_default_image": "/theme_zynthian/static/src/img/snippets/s_text_image.jpg",
        "website.s_three_columns_default_image_1": "/theme_zynthian/static/src/img/snippets/s_three_columns_1.jpg",
        "website.s_three_columns_default_image_2": "/theme_zynthian/static/src/img/snippets/s_three_columns_2.jpg",
        "website.s_three_columns_default_image_3": "/theme_zynthian/static/src/img/snippets/s_three_columns_3.jpg",
        "website.s_picture_default_image": "/theme_zynthian/static/src/img/snippets/s_picture.jpg",
    },
    "configurator_snippets": {
        "homepage": ["s_cover", "s_text_image", "s_three_columns", "s_picture", "s_call_to_action"],
    },
}

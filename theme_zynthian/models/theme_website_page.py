# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models

# Set by the team on the website page (publish, indexing): kept on updates
TEAM_FIELDS = ("is_published", "website_indexed")

SEO_FIELDS = (
    "website_meta_title",
    "website_meta_description",
    "website_meta_keywords",
    "website_meta_og_img",
)


class ThemeWebsitePage(models.Model):
    _inherit = "theme.website.page"

    # Default SEO of the pages shipped by a theme (same fields as the
    # "Promote" panel of the website builder on website.page)
    website_meta_title = fields.Char("Website meta title", translate=True)
    website_meta_description = fields.Text("Website meta description", translate=True)
    website_meta_keywords = fields.Char("Website meta keywords", translate=True)
    website_meta_og_img = fields.Char("Website opengraph image")

    def _convert_to_base_model(self, website, **kwargs):
        vals = super()._convert_to_base_model(website, **kwargs)
        if not vals:
            return vals
        # Only fill the SEO fields that are still empty on the website page:
        # what the team sets from "Promote" is kept on module updates.
        existing = self.copy_ids.filtered(lambda page: page.website_id == website)[:1]
        # A module update must not unpublish a page the team published (the
        # home page: its URL is the website homepage, a 404 there makes "/"
        # redirect to itself)
        if existing:
            for fname in TEAM_FIELDS:
                vals.pop(fname, None)
        for fname in SEO_FIELDS:
            if self[fname] and not (existing and existing[fname]):
                vals[fname] = self[fname]
        return vals

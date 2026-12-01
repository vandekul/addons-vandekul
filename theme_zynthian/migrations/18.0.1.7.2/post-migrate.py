# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""New assembling video of the V5.1 kit in the "Build it" blocks already
dropped in the product descriptions."""


def migrate(cr, version):
    cr.execute(
        """
        UPDATE product_template pt
           SET website_description = (
                SELECT jsonb_object_agg(k, replace(v, 'dtdIqBiWdjk', 'qtkk9Dkjmqk'))
                  FROM jsonb_each_text(pt.website_description) AS t(k, v))
         WHERE website_description::text LIKE '%%dtdIqBiWdjk%%'
        """
    )

from odoo import fields, models


class LibraryBook(models.Model):
    _inherit = "demo.library.book"

    genre = fields.Char()

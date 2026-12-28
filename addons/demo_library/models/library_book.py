from odoo import fields, models


class LibraryBook(models.Model):
    _name = "demo.library.book"
    _description = "Library Book"

    name = fields.Char(required=True)
    author = fields.Char()

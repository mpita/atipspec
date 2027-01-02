"""A town with a few books and readers, in a folder that is deleted afterwards."""

import os
import tempfile
import unittest
from unittest.mock import patch

from catalogue.books import add_book
from readers.cards import add_reader
from shared.tenant import for_town


class TownCase(unittest.TestCase):
    town = "thornbury"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(patch.dict(os.environ, {"LIBRARY_DATA": folder.name}))
        self.enterContext(for_town(self.town))
        for number, (title, author) in enumerate([("The Sea", "Ana Ruiz"), ("Bread at Home", "Tom Hill"), ("Winter Birds", "Ana Ruiz"),
                                                  ("A Short Walk", "Ida Moss"), ("Old Maps", "Tom Hill"), ("Night Trains", "Ida Moss")]):
            add_book(f"B{number}", title, author, 1500)
        add_reader("R1", "Carla")
        add_reader("S1", "Mr Webb", staff=True)

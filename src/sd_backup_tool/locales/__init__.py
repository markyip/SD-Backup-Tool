# -*- coding: utf-8 -*-
"""Translated user interface texts."""

from .translations import TEXTS

DEFAULT_LANG = 'zh_TW'


class LanguageManager:
    def __init__(self, language=DEFAULT_LANG):
        self.current = language if language in TEXTS else DEFAULT_LANG

    def get(self, key, *args):
        text = TEXTS[self.current][key]
        return text.format(*args) if args else text

    def next_language(self):
        """The language the switch button changes to."""
        codes = list(TEXTS)
        return codes[(codes.index(self.current) + 1) % len(codes)]

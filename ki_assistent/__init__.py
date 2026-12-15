# -*- coding: utf-8 -*-
"""QGIS-Plugin KI-Assistent."""


def classFactory(iface):  # noqa: N802 (Name von QGIS vorgegeben)
    from .ki_assistent import KiAssistentPlugin
    return KiAssistentPlugin(iface)

# config.py - Configuration centrale
"""
Configuration du bot Prédiction Football.

Réexporte tout depuis src/config.
"""

import os
import sys
import importlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

import src.config as _config_source

importlib.reload(_config_source)

from src.config import *  # noqa: F401, F403

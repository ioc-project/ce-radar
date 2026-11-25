"""Packaged input assets for the MAD attack env.

This package exists so bundled data files (``content.yaml`` plus the ``configs/``
and ``data_qa/`` trees) resolve via :mod:`importlib.resources` both when the
project is run in-place and when it is installed as a wheel. It carries no code.
"""

"""Silsila Aid: beneficiary deduplication without sharing names."""
from .linkage import Record, LinkScore, score_pair, build_idf
from .normalize import parse_name, fold, skeleton
from .privacy import encode as clk_encode, dice as clk_dice
__version__ = "0.1.0"
__all__ = ["Record", "LinkScore", "score_pair", "build_idf", "parse_name",
           "fold", "skeleton", "clk_encode", "clk_dice", "__version__"]

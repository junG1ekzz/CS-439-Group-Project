"""Visualization views for the Boom and Bust in the Game Industry dashboard."""

from src.views.timeline import TimelineView
from src.views.heatmap import HeatmapView
from src.views.segments import SegmentsView
from src.views.compare import CompareScatterView

__all__ = [
    'TimelineView',
    'HeatmapView',
    'SegmentsView',
    'CompareScatterView',
]

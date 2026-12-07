"""Year-range presets for Panel A and dashboard navigation."""

from __future__ import annotations

from dataclasses import dataclass
import pandas as pd


@dataclass(frozen=True)
class StoryAct:
    name: str
    label: str
    start: pd.Timestamp
    end: pd.Timestamp


STORY_ACTS: dict[str, StoryAct] = {
    '2020-2022': StoryAct(
        name='2020-2022',
        label='2020–2022',
        start=pd.Timestamp('2020-01-01'),
        end=pd.Timestamp('2022-06-01'),
    ),
    '2022-2024': StoryAct(
        name='2022-2024',
        label='2022–2024',
        start=pd.Timestamp('2022-05-01'),
        end=pd.Timestamp('2024-12-01'),
    ),
    '2025-2026': StoryAct(
        name='2025-2026',
        label='2025–2026',
        start=pd.Timestamp('2025-01-01'),
        end=pd.Timestamp('2026-10-01'),
    ),
    '2020-2026': StoryAct(
        name='2020-2026',
        label='2020–2026',
        start=pd.Timestamp('2020-01-01'),
        end=pd.Timestamp('2026-10-01'),
    ),
}

ACT_ORDER = ['2020-2022', '2022-2024', '2025-2026', '2020-2026']


def get_act(name: str) -> StoryAct:
    return STORY_ACTS.get(name, STORY_ACTS['2020-2026'])

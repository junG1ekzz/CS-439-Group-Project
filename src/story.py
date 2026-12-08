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
    '2020-2021': StoryAct(
        name='2020-2021',
        label='2020–2021',
        start=pd.Timestamp('2020-01-01'),
        end=pd.Timestamp('2021-12-01'),
    ),
    '2022-2023': StoryAct(
        name='2022-2023',
        label='2022–2023',
        start=pd.Timestamp('2022-01-01'),
        end=pd.Timestamp('2023-12-01'),
    ),
    '2024-2026': StoryAct(
        name='2024-2026',
        label='2024–2026',
        start=pd.Timestamp('2024-01-01'),
        end=pd.Timestamp('2026-10-01'),
    ),
    '2020-2026': StoryAct(
        name='2020-2026',
        label='2020–2026',
        start=pd.Timestamp('2020-01-01'),
        end=pd.Timestamp('2026-10-01'),
    ),
}

ACT_ORDER = ['2020-2021', '2022-2023', '2024-2026', '2020-2026']


def get_act(name: str) -> StoryAct:
    return STORY_ACTS.get(name, STORY_ACTS['2020-2026'])

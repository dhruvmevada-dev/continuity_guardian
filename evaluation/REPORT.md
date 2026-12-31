# Evaluation report

Synthetic clips from `evaluation/scenes.py`. Real footage will behave differently.

## Unchanged-frame filter

Highest score over all pairs in a clip. A pair is skipped when its score is below the threshold.

| Case | Expected | v1 score (skip < 0.015) | v2 score (skip < 0.03) | v1 | v2 |
|---|---|---|---|---|---|
| no_change | no issue | 0.0072 | 0.0074 | skipped | skipped |
| moved_prop | Prop | 0.0132 | 0.5866 | **MISSED** | sent |
| missing_prop | Prop | 0.0102 | 0.5857 | **MISSED** | sent |
| small_prop_added | Prop | 0.0072 | 0.2457 | **MISSED** | sent |
| wardrobe_glasses | Wardrobe | 0.0096 | 0.3060 | **MISSED** | sent |
| wardrobe_shirt | Wardrobe | 0.0077 | 0.4715 | **MISSED** | sent |
| posture_arm | Posture | 0.0125 | 0.4989 | **MISSED** | sent |
| lighting | Lighting | 0.2315 | 0.3716 | sent | sent |
| camera_shift | no issue | 0.0251 | 0.4007 | sent (extra work) | sent (extra work) |
| longer_take | no issue | 0.0072 | 0.0078 | skipped | skipped |
| different_fps | no issue | 0.0072 | 0.0114 | skipped | skipped |
| time_offset | no issue | 0.0072 | 0.0122 | skipped | skipped |

## Model: qwen3-vl:2b

One frame pair per case at 512 px, prompt version 2.0, filter bypassed.

| Case | Expected | Reported | Result | Seconds | Description |
|---|---|---|---|---|---|
| no_change | no issue | Prop | **false positive** | 62 | The blue cylindrical object on the table is missing a white top in Image 2. |
| moved_prop | Prop | Prop | found | 23 | The blue cylindrical object (likely a pen holder) is moved from the left side of the table to the right side. |
| missing_prop | Prop | Prop | found | 26 | The blue cylindrical object on the table is missing a white top in Image 2. |
| small_prop_added | Prop | Prop | found | 29 | A red cube is added to the table in Image 2. |
| wardrobe_glasses | Wardrobe | Wardrobe | found | 42 | Glasses removed from the character's face. |
| wardrobe_shirt | Wardrobe | Wardrobe | found | 39 | The most important difference is the change in the character's shirt color from blue to red. |
| posture_arm | Posture | Posture | found | 20 | The character raises their right arm in Image 2. |
| lighting | Lighting | Prop | found, wrong category | 19 | The blue bottle on the table is empty in Image 2 compared to Image 1. |
| camera_shift | no issue | Wardrobe | **false positive** | 20 | Glasses: Image 1 has glasses, Image 2 has glasses but different style. |
| longer_take | no issue | Prop | **false positive** | 19 | The blue cylindrical object on the table is missing in Image 2. |
| different_fps | no issue | Prop | **false positive** | 20 | The blue cylindrical object on the table is missing a white top in Image 2. |
| time_offset | no issue | Prop | **false positive** | 19 | The blue cylindrical object on the table is missing in Image 2. |

- Precision: 7/12 (58%)
- Recall: 7/7 (100%)
- Correct category among found issues: 6/7 (86%)
- Failed requests: 0
- Mean seconds per pair: 28.2

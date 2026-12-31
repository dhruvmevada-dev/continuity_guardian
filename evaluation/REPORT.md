# Evaluation report

Synthetic clips from `evaluation/scenes.py`. Real footage will behave differently.

## Unchanged-frame filter

Highest score over all pairs in a clip. A pair is skipped when its score is below the threshold.

| Case | Expected | v1 score (skip < 0.015) | v2 score (skip < 0.03) | v1 | v2 |
|---|---|---|---|---|---|
| no_change | no issue | 0.0070 | 0.0076 | skipped | skipped |
| moved_prop | Prop | 0.0131 | 0.5860 | **MISSED** | sent |
| missing_prop | Prop | 0.0101 | 0.5853 | **MISSED** | sent |
| small_prop_added | Prop | 0.0071 | 0.2435 | **MISSED** | sent |
| wardrobe_glasses | Wardrobe | 0.0095 | 0.3059 | **MISSED** | sent |
| wardrobe_shirt | Wardrobe | 0.0075 | 0.4721 | **MISSED** | sent |
| posture_arm | Posture | 0.0123 | 0.4969 | **MISSED** | sent |
| lighting | Lighting | 0.2314 | 0.3729 | sent | sent |
| camera_shift | no issue | 0.0249 | 0.4021 | sent (extra work) | sent (extra work) |
| longer_take | no issue | 0.0070 | 0.0076 | skipped | skipped |
| different_fps | no issue | 0.0070 | 0.0112 | skipped | skipped |
| time_offset | no issue | 0.0071 | 0.0127 | skipped | skipped |

## Model: qwen3-vl:2b

One frame pair per case at 512 px, prompt version 3.0, filter bypassed, looking for anything.

| Case | Expected | Reported | Result | Seconds | Description |
|---|---|---|---|---|---|
| no_change | no issue | Objects | **false positive** | 10 | The most important difference is the position of the blue object on the table. In Image 1, it is a white cylindrical object, while in Image 2, it is a blue cylindrical object. |
| moved_prop | Prop | Objects | found | 3 | The blue cylindrical object on the table is missing in Image 2. |
| missing_prop | Prop | Object | found | 4 | The most important difference is the blue cylindrical object on the table. In Image 1, it's a white object on top of a blue cylinder, but in Image 2, it's a white object on top of a blue cylinder. The blue cylinder is the same, but the white object is different. The blue cylinder is the same, but in |
| small_prop_added | Prop | Food | found | 3 | A red square object appears on the table in Image 2. |
| wardrobe_glasses | Wardrobe | Clothing | found | 4 | The most important difference is the glasses: in Image 1 they are large round glasses, in Image 2 they are small dots. The glasses are the most important difference. |
| wardrobe_shirt | Wardrobe | Clothing | found | 3 | The most important difference is the person's clothing: in Image 1, the person wears a blue shirt, while in Image 2, they wear a red shirt. |
| posture_arm | Posture | Body position | found | 4 | The most important difference is the character's raised arm in Image 2, which is not present in Image 1. |
| lighting | Lighting | Color | found | 3 | The most important difference is the blue color of the bottle on the table. In Image 1, it is blue, but in Image 2, it is a darker shade of blue. |
| camera_shift | no issue | Hair | **false positive** | 4 | The most important difference is the character's hair: in Image 1 it's a dark brown bowl cut, in Image 2 it's a lighter brown bowl cut. The character's hair is different. |
| longer_take | no issue | Screens | **false positive** | 3 | The most important difference is the laptop screen in Image 2 is darker than in Image 1. |
| different_fps | no issue | Objects | **false positive** | 3 | The most important difference is the position of the blue object on the table. In Image 1, it is a white cylindrical object, while in Image 2, it is a blue cylindrical object. |
| time_offset | no issue | Object | **false positive** | 3 | The most important difference is the blue cylindrical object on the left. In Image 1 it is a white object on top of a blue cylinder, but in Image 2 it is a white object on top of a blue cylinder. The object is the same, but the cylinder is different. The cylinder is the same, but the object is the 1 |

- Precision: 7/12 (58%)
- Recall: 7/7 (100%)
- Categories are free text in this mode, so they are not scored
- Failed requests: 0
- Mean seconds per pair: 3.8

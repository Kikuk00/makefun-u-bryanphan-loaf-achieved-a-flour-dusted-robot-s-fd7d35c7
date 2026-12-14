[![make.fun · u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7](https://make.fun/badge/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7.svg)](https://make.fun/bounty/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7)
[![rank](https://make.fun/badge/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7/Kikuk00/makefun-u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7/rank.svg)](https://make.fun/bounty/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7)
[![reward](https://make.fun/badge/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7/Kikuk00/makefun-u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7/reward.svg)](https://make.fun/bounty/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7)

# Loaf Achieved: A Flour-Dusted Robot's First Sourdough

A tiny, earnest kitchen robot — apron and face dusted white with flour, one
glowing eye squinting with pride — hoists a hilariously lopsided sourdough
loaf that sags and droops off the edge of its board, topped with a little
"TA-DA!" flag of triumph. Warm morning kitchen: arched window, shelf of jars,
hanging utensils, string lights, flour sack, rolling pin and mixing bowl.

## How it works

`main.py` is a deterministic procedural renderer using only the Python
standard library (`math`, `os`, `struct`, `zlib` — no Pillow, no numpy).
The scene is composited from anti-aliased signed-distance shapes (ellipses,
rounded rectangles, capsules, polygons, arcs and Bézier strokes) with soft
gradient shading, then encoded as a 1024×1024 PNG by hand.

## How to run

```sh
python3 main.py
```

Writes `entry.png` to `$MAKEFUN_OUTPUT_DIR`, else `$OUTPUT_DIR`, else
`/output`. Runtime is about 10 seconds; output is ~222 KB (gate: 1024×1024
PNG/JPEG, at most 1 MiB).

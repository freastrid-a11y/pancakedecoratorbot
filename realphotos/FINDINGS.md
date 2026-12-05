# Real photos: what the camera saw

Eight photos of one waffle with chocolate syrup in some of the squares (hand-poured; the robot wasn't ready yet), taken by the overhead camera from different distances and angles. Every photo went through the display's own detection with the **same settings**: threshold 55, diameter 150 mm, gap 4 mm, *hug* layout, 10 blueberries and 6 strawberry slices.

To make this again (for example after changing the code or adding photos):

```bash
python tests/real_photos.py
```

Then open `test-output/real-photos/report.html`. It shows every photo full size, the topping circles, a threshold sweep and the exported JSON. `notes.csv` describes each photo's conditions. It was filled in from looking at the photos, so correct it if it's wrong.

It's the same waffle with the same syrup in every photo, so good detection should give the same syrup coverage every time.

## Before and after the detection fixes

The first run showed two problems. Both are now fixed in `script.js` (see [the fixes](#the-fixes)).

| Photo | Conditions | Syrup before | Syrup after | Oval-ness before → after | Result after |
|---|---|---|---|---|---|
| heart-01 | close, straight down | 11.5% | 12.0% | 1.02 → 1.02 | ✅ |
| heart-05 | close, straight down | 11.1% | 11.7% | 1.02 → 1.01 | ✅ |
| heart-06 | close, straight down | 11.2% | 11.9% | 1.02 → 1.01 | ✅ |
| heart-02 | further away, wood at the left edge | **20.9%** | 11.6% | **1.64** → 1.03 | ✅ fixed |
| heart-07 | far away, whole tabletop in view | **5.3%** | 10.3% | **1.93** → 1.02 | ✅ fixed |
| heart-08 | far away, tabletop and arm in view | **31.7%** | 12.4% | **1.43** → 1.03 | ✅ fixed |
| heart-03 | close, tilted, glare on the syrup | 7.3% | 9.2% | 1.15 → 1.13 | ⚠️ better, tilt remains |
| heart-04 | close, tilted, glare on the syrup | 8.8% | 10.1% | 1.19 → 1.18 | ⚠️ better, tilt and a paper strip remain |

The spread across all eight photos went from **5.3–31.7%** to **9.2–12.4%**. The drawn demo pancakes give exactly the same results as before.

Before (the waffle on the left, what the camera found on the right):

![Before the fixes](findings/before.jpg)

After:

![After the fixes](findings/after.jpg)

## What we learned

**1. A close, straight-down photo works well.** In heart-01, -05 and -06 the green circle sits on the waffle edge, the pink covers the syrup squares, and all 16 toppings fit. The threshold isn't critical either: anywhere from 45 to 65 changes the coverage by only about ±1 point.

**2. Wood in the picture used to break the pancake finder (heart-02, -07, -08).** The finder kept every golden-brown pixel and fitted one circle around all of them. Light wood is golden-brown too, so the circle grew to cover the table. The white paper then counted as syrup, and toppings were placed off the waffle. Fixed.

**3. Glare used to split the syrup apart (heart-03, -04).** Shiny highlights on the syrup are white, so they weren't counted as syrup, and a topping could land where the camera missed syrup. Fixed. These two still come out at 9–10% instead of about 12%, because they're tilted. That's not a detection problem, and the next section explains it.

**4. What the fixes can't solve:**
- **Tilt.** The waffle looks oval (1.13–1.18), so the round outline fitted around it covers some paper, and sizes in mm are off by up to about 15% in one direction. In heart-04, a strip of paper above the waffle, inside that outline, is still counted as syrup.
- **Distance.** In heart-07 and -08 the waffle is only about 30% of the frame. Detection still works, but each pixel of the shrunken image the detection runs on is about 3–4 mm. Toppings can then come out 1.7–2.5 mm from the syrup instead of the 4 mm gap.
- **Lighting** barely changed between these photos (waffle brightness 43–50% in all eight), so they don't show how much lighting matters.

## The fixes

Both are in `analyze()` in `script.js`:

- **Pick the pancake, not every golden thing.** The golden-brown pixels are split into separate areas. Each one is scored by size × how solid and round it is. A table around the paper is big but hollow, so it loses to the waffle. Small pieces inside the winner's outline (when syrup cuts across the pancake) are kept with it. The outline is fitted to that area only, and the "typical pancake colour" is taken from it only.
- **Glare counts as syrup.** Grey pixels (a highlight and its blurred edge) are added to the syrup, but only in small patches that touch the syrup. Then tiny holes completely surrounded by syrup are filled. Large enclosed areas, like the inside of the heart outline, are left alone.

`pi/ilc/vision.py`, the Python copy of the detection used by the ILC learning loop, doesn't have these fixes yet.

## What to do next

On the robot:

- **Fix the camera height** so the pancake fills most of the frame, like heart-01/05/06.
- **Mount the camera straight down.** Tilt is now the main remaining error.
- **Use soft, diffuse light** anyway. Glare is handled now, but less glare is still more reliable.

In the code:

- **Ignore syrup touching the edge of the outline**, which would remove the paper strip in heart-04. Syrup the robot draws stays away from the pancake edge.
- **Warn on the display** when the pancake looks oval, so a tilted camera is obvious at once.
- **Copy the fixes into `pi/ilc/vision.py`**, so the learning loop sees the same syrup as the display.

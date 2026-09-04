# What the sources say about the daily methods

**Secondary sources read 4 September 2026; the three primary papers read the same day, once they
were obtained.** This file holds no expected values. It records what each source actually says,
quoted rather than paraphrased, so that the formulas can be typed from a reading rather than from
recollection — which is what the requirements demand before any of these methods is implemented.

**Every question the requirements listed as unanswerable from memory is now closed**, and each is
marked below with what closed it. Two smaller things opened in their place, and those are marked
too. A gap written down is a gap somebody can close.

---

## Sources

### Primary, held in `docs/refs/`

| Source | What it settles |
| --- | --- |
| Baskerville, G.L. and P. Emin. 1969. Rapid estimation of heat accumulation from maximum and minimum temperatures. *Ecology* 50(3):514–517 | that the sixth method is the single sine; both cutoff definitions |
| Allen, J.C. 1976. A modified sine wave method for calculating degree days. *Environ Entomol* 5(3):388–396 | the half-day sine formulas for all six cases, and which day the double methods read |
| Zalom, F.G., P.B. Goodell, L.T. Wilson, W.W. Barnett and W.J. Bentley. 1983. *Degree-days: the calculation and use of heat units in pest management.* UC DANR Leaflet 21373 | validation values for four methods over six cases; that the averaging method has no upper threshold |

**These are copyrighted papers sitting in a repository whose history gets published.** They are
currently tracked rather than ignored. Worth deciding deliberately before the first commit that
includes them.

### Secondary, read from the web

| Source | Read from |
| --- | --- |
| Roltsch, W.J., F.G. Zalom, A.J. Strawn, J.F. Strand and M.J. Pitcairn. 1999. Evaluation of several degree-day estimation methods in California climates. *Int J Biometeorol* 42:169–176 | `discoverlife.org` mirror, full text |
| USpest.org, *Degree-Day Calculation Methods* | `uspest.org/CalcMethods.html` |
| USpest.org, *Degree-Day Calculation formulas for IPM models* | `uspest.org/wea/wea3.html` (older, coarser constants) |
| UC IPM, *Degree-day calculation and cutoff methods* | `ipm.ucanr.edu/WEATHER/ddconcepts.html` |
| R.L. Snyder, *Hand Calculating Degree Days*, UC Davis, 2001 | `biomet.ucdavis.edu`; see the fixture note beside it |
| `degday` R package, UC ANR IGIS | `ucanr-igis.github.io/degday/`, source from the CRAN mirror `github.com/cran/degday` |
| Degree Day Validation Challenge, UC ANR IGIS | `github.com/UCANR-IGIS/degree-day-challenge`, MIT licensed; a year of weather and UC IPM's answers for it — see the fixture note |
| McMaster, G.S. and W.W. Wilhelm. 1997. Growing degree-days: one equation, two interpretations. *Agric For Meteorol* 87:291–300 | not read directly; reached through `degday`, which implements it and links it |

Still unread, and none of them blocks anything now: Arnold 1960, Sevacherian et al. 1977, Lindsey
and Newman 1956, Snyder 1985.

---

## Baskerville-Emin is the single sine — closed

**Closed by reading the 1969 paper.** It presents one method: fit a sine curve to a single day's
maximum and minimum and measure the area above a threshold. There is no double method in it and no
second method of any kind. So the sixth name in the method list is the single sine, and the
requirements' instruction — implement one, alias the other, note it — is the one that applies.

The paper extends Arnold (1960), whose method "does not allow for the introduction of an upper
temperature threshold". Adding that threshold is what the paper is for, and it is where both
cutoffs come from.

Its four cases:

1. Daily minimum above the lower threshold, no upper threshold. "the heat units are calculated
   directly from the difference between the mean daily temperature and the threshold."
2. Daily minimum below the lower threshold, no upper threshold. The sine integral.
3. Daily maximum exceeds the upper threshold, **horizontal cutoff**.
4. Daily maximum exceeds the upper threshold, **vertical cutoff**.

The paper claims a precision "in the order of ± 5%" against thermograph traces, and is careful that
this is an approximation of a diurnal curve rather than a measurement.

### It also carries a published table and a worked example

Table 1 gives whole degree-days for a lower threshold of 51 °F, minimums from 0 to 50 °F and
maximums from 52 to 120 °F, with the worked example: "maximum = 80°F, minimum = 47°F, heat units =
13".

**That example reproduces**: the formula below gives 13.0985, which rounds to the published 13.

The table itself is not transcribed here. It is a scanned array of several thousand integers, and
integers rounded to whole degree-days make a coarse check next to Zalom's two-decimal values. The
worked example is recorded as a fixture-grade value; the table is noted so nobody has to rediscover
that it exists.

---

## The two cutoffs, from the source that introduced them — closed

**Horizontal**, the paper's case 3:

> "The application of the upper threshold in this manner is somewhat artificial in that heat is
> accumulated at a constant rate for the period when the temperature exceeds the upper limit (K3).
> The technique has proven useful, however, where temperatures above the upper threshold diminish
> rather than arrest a process."

And the arithmetic, stated as a procedure over its table: read the total heat units for the day
ignoring the upper limit, then read them again with the upper limit as the base, and "The heat
units between the two limits K1 and K3 are given by the difference between the two values."
**Subtracted once.** That matches UC IPM, Roltsch, and USpest's code.

**Vertical**, the paper's case 4:

> "Here no heat units are accumulated for the period when the temperature exceeds the upper
> threshold (K2). This approach is useful where temperatures in excess of the upper threshold
> arrest a process."

**This settles something the secondary sources left ambiguous, and the distinction matters.**
Vertical suppresses the contribution *for the period the temperature is above the threshold*. It
does not zero the whole day. A day that spends its afternoon above the upper threshold still
accumulates whatever it earned between the two thresholds during the rest of the day. Read
casually, "no development occurs when a temperature is above the upper threshold" can be taken to
mean the day scores nothing, and at least one implementation does exactly that — see the note on
the averaging method below.

**The intermediate cutoff remains out**, and the reading strengthened the case rather than
weakening it. Roltsch, whose author list includes Zalom, states flatly that it "has not been
published", and defines it as the horizontal result minus the gap between the uncapped and
horizontal results — which is the area above the upper threshold subtracted twice, and is what
sends a daily value negative. Baskerville and Emin do not mention it. It has no primary source.

---

## The formulas, and one expression that covers every case

Allen 1976 gives half-day formulas for the six cases. Writing `mean` and `amp` for the half-day's
average and amplitude, `base` and `upper` for the thresholds:

```
theta1 = arcsin((base  - mean) / amp)      crossing of the lower threshold
theta2 = arcsin((upper - mean) / amp)      crossing of the upper threshold

horizontal:  ( (mean - base) * (theta2 - theta1)
             + amp * (cos theta1 - cos theta2)
             + (upper - base) * (pi/2 - theta2) ) / (2*pi)

vertical:    ( (mean - base) * (theta2 - theta1)
             + amp * (cos theta1 - cos theta2) ) / (2*pi)
```

**These were transcribed from the rendered page, not from the scan's text layer.** Allen's Table 1
came through optical character recognition badly mangled, and the first reading of case 6 here was
reconstructed by derivation rather than read. Rendering page 389 at 400 dpi confirmed the
derivation: the expression above is Allen's equations 13, 15 and 16 character for character. Zalom
prints the same expression in his Table 5, over π rather than 2π because it is a whole day. Worth
recording that the reading was checked, because two of Zalom's validation values disagree with it
and the first suspect had to be the reading itself.

**Allen says in the paper that his case 6 covers cases 4 and 5** when a crossing angle reaches the
end of its range — one case falls out when `theta1` saturates, the other when `theta2` does. Clip
each `arcsin` argument to `[-1, 1]` and that saturation happens on its own, so **the expression
above covers all six cases with no branch on the data at all**, including the two where the day
lies entirely above or entirely below both thresholds.

That is the requirements' own argument for clipping, made by the method's author in 1976 and for
the same reason: the alternative is a branch, and here there is nothing to branch on. It is worth
recording that the two arrived at it independently, because it means the clip is the published
method rather than a numerical convenience laid over it.

**A whole-day value is twice the half-day value** for the single methods, and the sum of two
half-day values for the double methods. Allen notes this works "because of the symmetry of the
sine wave".

### Two traps in that expression

**No upper threshold is not an infinite upper threshold.** Passing infinity makes `theta2`
saturate at `pi/2` correctly, but then the capped term is `(inf - base) * 0`, which is not zero —
it is a missing value, and it silently poisons every no-upper-threshold result. The term has to be
dropped rather than evaluated. This was found by making the mistake while checking the formulas
against Baskerville and Emin's worked example, which came back missing rather than wrong.

**Zero amplitude** divides by zero, at flat and fill-valued cells. The requirements already call
for guarding the divisor and falling through to the simple average, which is the correct limit.
USpest's implementation reaches the same place differently, and the older copy of it has no guard
at all.

### The triangle methods

The same construction on a linear ramp rather than a sine. Writing the area above a threshold under
a whole-day triangle:

```
tmax <= threshold                ->  0
tmin >= threshold                ->  (tmax + tmin)/2 - threshold
otherwise                        ->  (tmax - threshold)^2 / (2*(tmax - tmin))
```

and the horizontal-cutoff value is the area above `base` minus the area above `upper`. Read from
USpest's six-branch step list, confirmed against the same site's older half-day routine, derived
geometrically, and — the check that counts — reproduced against Zalom's published values.

---

## Which day the double methods read — closed, forward

**Allen's subroutine signature settles it**: `SUBROUTINE DDAY (TMIN1, TMAX, TMIN2, TUP, TLO, AHDD,
ACDD)`, with the text "The procedure is then repeated using the 2nd minimum (TMIN2) to calculate
the HDD and CDD for the 2nd half-day."

Zalom says the same in words: the double sine "fits a sine curve through the minimum temperature of
the day and the maximum temperature of the day. It then fits separate sine curves through the
maximum-temperature period of the day and the mimimum-temperature of the next day."

And Zalom's Table 7 settles it numerically, which is stronger than either: its published double
values reproduce only when the following day's minimum is used, and then they reproduce exactly.

So a series emits a missing value on its **last** day, as the requirements say.

**USpest.org describes the opposite convention** — its double methods run from yesterday's maximum
through today's minimum to today's maximum. That is a coherent windowing and it is not the
published one. Anyone comparing our output against USpest will find a systematic offset; it is not
ours to fix.

**One more warning, from `degday`:** when the following day's minimum is absent it substitutes the
same day's minimum. That is precisely the silent fall back to the single-curve variant the
requirements forbid, sitting in a package our own reference sources point at.

---

## The averaging method has no upper threshold — and that resolves the DDRP question

**Zalom, verbatim: "This averaging method ignores the upper threshold."**

Table 8 confirms it numerically and leaves no room for interpretation. Over a fourteen-day run of
days lying entirely above both thresholds, the averaging method accumulates **637** while every
other method accumulates **490**. With thresholds of 55 and 90, 490 is exactly fourteen times the
thermal window. A method producing more than the full window per day is not capping at anything.

So the published averaging method applies **neither** cutoff. It is the mean minus the base,
floored at zero, and the upper threshold plays no part. Roltsch is consistent with this: it
assessed the cutoffs "when used with triangulation and sine-wave degree-day estimation methods",
and did not apply them to averaging at all.

**USpest's averaging is USpest's own extension.** Its method `[A]` adds an upper threshold to a
method that was published without one, and does it in two different ways in adjacent branches:

> "The method implements horizontal cutoff except when the whole day is above the upper threshold
> (Tmin > Thi) it uses vertical cutoff."

```
If Tmax < Tlow, set DDs=0 and stop.
If Tmin > Thi,  set DDs=0 and stop.
If Tmax > Thi,  set Tmax = Thi.
set DDs=(Tmax + Tmin) / 2 - Tlo.
if DDs < 0, set DDs=0.
```

**Its second line is not the vertical cutoff either.** Baskerville and Emin's vertical suppresses
development only for the period above the threshold; USpest's line zeroes the entire day. For a day
lying wholly above the upper threshold the two happen to agree, which is why the label passes
unnoticed — but the rule that produces it is the stricter one.

So there are three different answers in circulation for a day entirely above the upper threshold:
the full thermal window under a true horizontal cutoff, zero under USpest's averaging, and — under
the published averaging method — the plain mean minus the base, uncapped and larger than the window.

### What current implementations do, which is none of the above

Zalom is forty years old, so the question of whether practice has moved since is a real one. It
has, and not toward USpest.

**`degday`** is the closest thing to a current reference implementation: an R package on CRAN from
UC ANR IGIS, the same institution as UC IPM, stating that its formulas follow UC IPM's. It takes
the averaging method from McMaster and Wilhelm 1997 rather than from Zalom, and offers the two
interpretations that paper is named for:

```r
## simp_avg_zero_method == 1   (the default; "Most studies and applications use" it)
temp_avg <- (daily_max + daily_min) / 2
temp_avg[which(temp_avg < thresh_low_use)] <- thresh_low_use
temp_avg[which(temp_avg > thresh_up_use)]  <- thresh_up_use
degday <- temp_avg - thresh_low_use

## simp_avg_zero_method == 2   ("Some studies (notably corn)")
## clamp daily_min and daily_max each into [thresh_low_use, thresh_up_use], then
degday <- ((daily_max + daily_min) / 2) - thresh_low_use
```

The first clamps the mean, the second clamps the two temperatures before averaging. **Under both,
a day lying entirely above the upper threshold yields the full thermal window**, because
everything gets clamped to the upper threshold and the subtraction leaves `upper - base`. Neither
returns zero. Both are the horizontal cutoff, applied consistently.

The same file refuses the other two cutoffs outright, for every method:
`if (cutoff != "horizontal") stop(paste0("The ", cutoff, " cutoff method is not yet supported"))`.
A current, maintained package ships horizontal only.

**Do not copy its handling of a missing upper threshold.** It substitutes a magic number —
`thresh_up_use <- ifelse(is.null(thresh_up), 200, thresh_up)` — and its own error text tells
callers "If the parameters you were given do not include an upper threshold, pass a large number
like 200." That is the sentinel `pitfalls.md` warns about, and it is the same trap as the infinity
above: absence of a threshold is not a very large threshold.

### So there are three answers in circulation

For a day lying entirely above the upper threshold, under the averaging method:

| source | result | what it amounts to |
| --- | --- | --- |
| Zalom 1983, and the method as published | the plain mean minus the base, uncapped | no upper threshold at all |
| `degday`, McMaster and Wilhelm | the full thermal window | horizontal, consistently |
| USpest, and DDRP following it | zero | neither cutoff as anyone defines it |

**Practice has moved since 1983, and it moved toward horizontal.** The modern averaging method
takes an upper threshold, which Zalom's did not, and applies it as a clamp. Nothing current found
here zeroes the day.

### How far apart the four actually sit

Measured over the Esparto-A 2020 year that the UC IPM fixture uses, at four threshold pairs. Three
structural facts came out, and they are properties of the definitions rather than of that weather.

**`degday` method 1 is exactly Zalom with a ceiling.** Clamping the mean into `[base, upper]` and
subtracting the base is `min(Zalom, upper - base)` — algebraically, not approximately. So the two
agree on every day where Zalom returns no more than the full thermal window, and differ only where
Zalom would return more than the window itself. On the 55/90 and 48/100 windows they differ on
**zero days of 366** and the season totals are identical. On a 50/86 window, three days. Only on a
narrow 50/70 window does it bite, at 144 days and 21%.

**`degday` method 2 is a different method, not a cutoff variant.** It clamps at the *lower*
threshold as well, so it changes cold days, where neither an upper threshold nor a cutoff is
involved. It differs from the other two on 166 to 351 days out of 366 at *every* window tested,
including the widest, running about 10% high. A day of 45–70 °F on a 55/90 window scores 7.5 under
it against 2.5 under the other three.

**USpest's zeroing costs the whole window on the days it fires.** Largest single-day gap against
Zalom is 37.0 degree days on a 50/70 window — more than the window itself, because Zalom is
uncapped. On a wide window it nearly vanishes (9 days, 0.2% on the season), which is why the
behaviour survives unnoticed: it only shows up where the cap is tight.

**The season spread across all four** runs from 1.10x on a wide window to 1.69x on a narrow one.
The choice is nearly free when the cap rarely engages and dominates when it engages often.

**What this means for us.** Three options worth considering, and USpest's is not among them: refuse
an upper threshold, matching the method as originally published; take method 1, which is that same
method with a ceiling at the thermal window; or take method 2, which is a separate method that
happens to be called an average. That is a decision rather than a reading, and it is left open
here.

**Nothing external can settle it.** UC IPM's calculator does not offer an averaging method, so the
validation challenge has no column for it, and neither does the Python implementation submitted to
that challenge. Whatever is chosen will be checked against its own definition and against the
library's other methods, never against a published table.

---

## What is still open

**Whether `average` should accept an upper threshold at all.** The method as originally published
has none; current practice adds one and clamps. Both are defensible, USpest's is neither, and this
is a decision rather than a reading.

*(No longer open: two of Zalom's Table 7 values. They contradict the leaflet's own Tables 4 and 5,
which is an inconsistency inside the leaflet rather than a gap in the reading. The fixture note
records how that was established.)*

*(No longer open: whether the vertical cutoff has anything to check against. It does — UC IPM
publishes a vertical column for all four methods over 366 days, and all four reproduce. This
section previously said no such reference existed.)*

**Why UC IPM's intermediate cutoff disagrees with the published definition on the sine methods but
not the triangle ones.** Not worth answering while the cutoff stays deferred, but recorded because
it is evidence about the cutoff rather than about us: the reference implementation is internally
inconsistent about a method that was never published. The fixture note has the numbers.

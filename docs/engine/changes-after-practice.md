# Engine changes made after seeing practice results

Study A tests the engine on hidden data. Until the engine is frozen, we may improve it using the
public practice data. This page records each change, so that the write-up can be open about it.
Every number here comes from tables that were used to choose the change, or from tables that the
engine's author made up. **None of them is a result. Do not quote them.**

## 1 January 2027: the curve check

**What we saw.** On practice data, the engine missed most S-shaped curves. It also missed many
multiplied inputs in tables with 200 rows. The rival method "combined tests" looked likely to find
more S-shaped curves once it included cubes.

**Why.** The engine tried the square of each column, but a square cannot follow an S. Products were
tested only when there were 20 rows for every column and added term, which 200-row tables did not
have.

**What changed**

1. Each column's square and cube are now tested together, one column at a time.
2. Each pair of columns is multiplied and tested one pair at a time, so small tables can be tested.
3. Values beyond 2 standard deviations are pulled in before these tests. We tried five versions, and
   the limit of 2 gave fewer false alarms than no limit, and found more curves.
4. When several columns look curved, the clearest is dealt with first and the others are tested
   again. Otherwise a straight column that moves with a curved one would be blamed too.
5. The re-test after a fix uses the same new tests, so squared terms no longer pass when an S shape
   is left over.

**What we compared.** Nine ways of combining the tests, on 3,000 clean tables and 1,800 curved
tables at each size. Testing columns one by one without RESET found slightly more on practice data.
We kept RESET, because every practice curve involves one or two columns, and RESET is the test that
can see a curve spread over many.

**Old and new engine on the same new tables**, each set to at most 5% false alarms overall. Each
share is from 72 tables, so a difference of 10 points can be chance.

| Right cause named | 200 rows, old | 200 rows, new | 1,000 rows, old | 1,000 rows, new |
|---|---|---|---|---|
| S shape | 11% | 78% | 42% | 100% |
| Product | 56% | 85% | 100% | 100% |
| Hinge | 75% | 79% | 100% | 100% |
| Levelling off | 76% | 83% | 100% | 100% |
| Uneven noise, gradual | 85% | 86% | 99% | 96% |
| Uneven noise, two groups | 58% | 61% | 100% | 94% |
| Errors linked over time | 75% | 76% | 100% | 97% |

The last three rows are a little lower at 1,000 rows. We checked this on 2,500 tables of each kind,
and the new curve check raises no more false alarms on uneven or linked noise than the old one did.

**Shapes that are not in the practice data.** A cubic and a wave went from almost never found to
always found at 1,000 rows. A U shape in 200 rows went from 81% to 75%, within chance.

**Is the comparison still fair?** Pulling in far-out values would help the rival method "combined
tests" too, so we suggested it to Person B. In our trial it closed most of the gap. At 1,000 rows
the two methods then did about equally well.

**What is still weak.** One step up or down is found in 60% of 200-row tables. On clean tables with
80 rows, the curve check raises a false alarm about 7% of the time instead of 5%.

# Long-term lines (5Y/10Y trend support + 200W MA): backlog

Market God's NICE items from the 28 Nov 2026 live review. These are logged
here and are NOT in live fixes 1 (branch grok/live-fixes-1). Each needs
Sunil's go before anyone builds it.

1. Right-edge tag names: label the MA tag "200W MA" (and the BTC tag)
   the way live fixes 1 names "Support" and "Trigger".
2. Tooltip: show the trend-support value and the 200W MA value for the
   hovered day.
3. 10Y range chip clips on narrow screens. Check it at 320 to 390 px.
4. MA note: say the latest MA value includes the in-progress week (the
   in-progress week's close is in the 200-week average).
5. floorNow is shown "as of Nov 22" (the last completed Sunday) but is the
   current-week projected level. Label it as this week's level, or show
   the last completed week's value with that date.
6. Pre-Sep-2014 BTC history is daily averages (blockchain.info market
   price), not closes. Say so in the 10Y/Max note, or start the MA/floor
   inputs at 17 Sep 2014.
7. Fixture notes: the MA was first broken on 13 Jun 2022, not Nov 2022
   (fix the fixture/test wording "Nov 2022 break"). Also fix the
   "Summer 2026 brush 3 of 3" note in the floor fixture.

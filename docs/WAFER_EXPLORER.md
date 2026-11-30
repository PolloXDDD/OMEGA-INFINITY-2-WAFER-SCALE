# Full wafer explorer

Open wafer-explorer.html locally in a browser. This is the full architectural **position map**, not a transistor-level layout, routed netlist, or mask data. The 207 mm square has 1,000,000 by 1,000,000 nominal 207 nm sites. One site is reserved for AIN. The 10,000 logical z planes are projected into a 100 by 100 mosaic; they are not physical metal layers. The displayed vertical separation is schematic. No physical routing or matching of path lengths has been demonstrated. The 15-cell IHP reference and its verification workflow remain separate.

The coordinate transform is bijective: col = ((z % 100 + 50) % 100) * 10000 + 2*x + s; row = (z // 100) * 10000 + y. Inverse: x=(col%10000)//2, y=row%10000, z=(row//10000)*100+(col//10000+50)%100, s=col%2. The source maps to (505000,505000). This is an indexing convention, not a placement optimization. There is no assigned physical standard cell at each site. The target density is not qualified by IHP, Intel or TSMC.

JavaScript syntax and 10,000 sample coordinate round trips checked locally. Browser rendering has not been tested interactively.

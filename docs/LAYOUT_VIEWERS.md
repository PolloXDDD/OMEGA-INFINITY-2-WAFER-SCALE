# Layout visualization

The workflow exports a self-contained `layout-3d.html` and a 2D viewer in the `omega-physical-verification` artifact. Download and extract the artifact, then open the HTML in a browser. Drag to orbit, scroll to zoom, Shift-drag to pan, and use the vertical exaggeration slider and layer toggles. The 3D preview reads the raw reference GDS, not the full wafer or the filled layout. It extrudes selected IHP process polygons with illustrative layer heights and depth sorting (not WebGL, no transistor simulation). The local generation and JS syntax check were performed on the first run GDS. Browser interaction and the new CI job still need verification.

The actual [Tiny Tapeout GDS Viewer](https://gds-viewer.tinytapeout.com/?pdk=ihp-sg13g2) supports IHP SG13G2, GDS/OASIS and local drag/drop. For the filled layout, load filled.gds or filled.oas if generated. This avoids publicly hosting new binary files or requiring GitHub Pages. The official source is https://github.com/TinyTapeout/tinytapeout_gds_viewer . The illustrative stack heights use the IHP mapping from its src/pdk_layers.js; not certified PDK cross-section dimensions.

The verification workflow still executes DRC, LVS and PEX. No verification rule is waived by visualization.

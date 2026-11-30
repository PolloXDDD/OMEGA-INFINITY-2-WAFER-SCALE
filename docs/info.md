# OMEGA INFINITY 2 — Tiny Tapeout reference

## How it works
Independent bounded digital CNF evaluator, 4 variables and up to 6 configurable clauses. Each of 16 assignments is evaluated in parallel. This is not an implementation of the trillion-gate wafer or its analog diamond; hardware grows exponentially in variable count. Uses the official TT IHP digital interface.

## How to test
Hold reset low for at least one rising clock edge, then release. Set ui_in[3:0] to the positive literal mask and ui_in[7:4] to the negative mask. Set uio_in[2:0] to a clause index 0–5, bit 3 to enable, bit 4 to write. On a rising edge with ena high, the selected clause is stored. Invalid indices 6–7 leave state unchanged. Deassert write. uio_in[6:5] selects page 0 (assignment bitmap 0–7), 1 (8–15), 2 (SAT bit 0), 3 (active-clause mask). All bidirectional pins are inputs. An active empty clause is false, and an empty CNF is true. Clock target 10 MHz; physical timing must be checked.

## External hardware
Tiny Tapeout carrier board and normal digital interface only. No external analog components. Not submitted for fabrication. The IHP SG13G2 2x2-tile choice is a provisional build target, not a reservation. Template upstream: https://github.com/TinyTapeout/ttihp-verilog-template/tree/1b6c4c79c9f29510ba8bfe4a61c7dfcc9f202063. Upstream template license is retained separately.
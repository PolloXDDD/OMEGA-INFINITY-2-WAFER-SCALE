create_clock -name clk -period 100 [get_ports clk]
set_input_delay 20 -clock clk [get_ports {ena rst_n ui_in* uio_in*}]
set_output_delay 20 -clock clk [all_outputs]

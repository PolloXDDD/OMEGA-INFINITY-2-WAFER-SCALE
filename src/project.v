`default_nettype none
// SPDX-License-Identifier: Apache-2.0
// Tiny Tapeout bounded Boolean reference. Not the full wafer or analog diamond.
module tt_um_polloxddd_omega_infinity_2 (
 input wire [7:0] ui_in, output wire [7:0] uo_out,
 input wire [7:0] uio_in, output wire [7:0] uio_out,
 output wire [7:0] uio_oe, input wire ena, clk, rst_n
);
 reg [23:0] pos, neg;
 reg [5:0] active;
 integer i;
 always @(posedge clk) begin
   if (!rst_n) begin
     pos <= 0; neg <= 0; active <= 0;
   end else if (ena && uio_in[4]) begin
     for (i=0; i<6; i=i+1) begin
       if (uio_in[2:0] == i[2:0]) begin
         pos[i*4+:4] <= ui_in[3:0];
         neg[i*4+:4] <= ui_in[7:4];
         active[i] <= uio_in[3];
       end
     end
   end
 end
 wire sat;
 wire [15:0] satisfying;
 omega_sat_reference #(.N(4),.M(6)) solver
   (.pos(pos),.neg(neg),.clause_enable(active),.sat(sat),.satisfying(satisfying));
 // uio[6:5] select output page: 0=low bitmap, 1=high bitmap,
 // 2=SAT flag in bit 0, 3=active clause mask.
 assign uo_out = !ena ? 8'b0 :
                 uio_in[6:5]==2'd0 ? satisfying[7:0] :
                 uio_in[6:5]==2'd1 ? satisfying[15:8] :
                 uio_in[6:5]==2'd2 ? {7'b0,sat} : {2'b0,active};
 assign uio_out = 8'b0;
 assign uio_oe = 8'b0;
 wire _unused = &{uio_in[7],1'b0};
endmodule
`default_nettype wire

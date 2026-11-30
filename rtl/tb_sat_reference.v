module tb;
localparam N=4,M=6;
reg [N*M-1:0] pos,neg;
reg [M-1:0] en;
wire sat;
wire [(1<<N)-1:0] satisfying;
omega_sat_reference #(.N(N),.M(M)) dut(pos,neg,en,sat,satisfying);
integer i,a,c;reg ok;reg [(1<<N)-1:0] expect_mask;
integer tests=0;
task check;
begin
  #1;
  expect_mask=0;
  for(a=0;a<(1<<N);a=a+1) begin
    ok=1;
    for(c=0;c<M;c=c+1)
      if(en[c] && ((pos[c*N+:N]&a[N-1:0])==0) &&
         ((neg[c*N+:N]&~a[N-1:0])==0)) ok=0;
    expect_mask[a]=ok;
  end
  if(satisfying!==expect_mask || sat!==( |expect_mask)) $fatal(1,"SAT mismatch");
  tests=tests+1;
end endtask
initial begin
  pos=0;neg=0;en=0;check;
  en=1;check;
  pos=1;neg=16;en=3;check;
  for(i=0;i<1000;i=i+1) begin
    pos=$random;neg=$random;en=$random;check;
  end
  $display("PASS %0d Boolean reference cases",tests);$finish;
end
endmodule

// Bounded independent Boolean SAT reference, not mapped to the analog wafer.
// Positive/negative mask per clause, clause_enable selects active clauses.
// Enumerate all assignments in parallel: exponential hardware, no P=NP claim.
module omega_sat_reference #(
    parameter N=4,
    parameter M=6
)(
    input wire [N*M-1:0] pos,
    input wire [N*M-1:0] neg,
    input wire [M-1:0] clause_enable,
    output wire sat,
    output wire [(1<<N)-1:0] satisfying
);
    genvar a,c;
    generate for (a=0;a<(1<<N);a=a+1) begin: assignment
        localparam [N-1:0] X=a;
        wire [M-1:0] ok;
        for(c=0;c<M;c=c+1) begin: clause
            assign ok[c]=!clause_enable[c] ||
                    (|(pos[c*N+:N]&X)) ||
                    (|(neg[c*N+:N]&~X));
        end
        assign satisfying[a]=&ok;
    end endgenerate
    assign sat=|satisfying;
endmodule

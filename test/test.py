# SPDX-License-Identifier: Apache-2.0
import random
import cocotb
from cocotb.triggers import Timer

async def tick(dut):
    dut.clk.value=0
    await Timer(100,unit="ns")
    dut.clk.value=1
    await Timer(100,unit="ns")
    dut.clk.value=0
    await Timer(100,unit="ns")

async def load(dut, clauses):
    for i,(p,n,en) in enumerate(clauses):
        dut.ui_in.value=p|(n<<4)
        dut.uio_in.value=i|(en<<3)|16
        await tick(dut)
    dut.uio_in.value=0
    await Timer(100,unit="ns")

async def check(dut,clauses):
    expected=sum(1<<a for a in range(16) if all(not e or (p&a) or (n&(~a&15)) for p,n,e in clauses))
    for page,val in ((0,expected&255),(1,expected>>8),(2,int(bool(expected))),(3,sum(e<<i for i,(_,_,e) in enumerate(clauses)))):
        dut.uio_in.value=page<<5
        await Timer(200,unit="ns")
        assert int(dut.uo_out.value)==val,(page,val,int(dut.uo_out.value))
        assert int(dut.uio_oe.value)==0
        assert int(dut.uio_out.value)==0

@cocotb.test()
async def sat_reference(dut):
    dut.clk.value=0;dut.ena.value=1;dut.rst_n.value=0
    dut.ui_in.value=0;dut.uio_in.value=0
    await tick(dut)
    dut.rst_n.value=1
    zero=[(0,0,0)]*6
    await check(dut,zero)
    rng=random.Random(2026)
    cases=[[(0,0,1)]+zero[1:],[(1,0,1),(0,1,1)]+zero[2:],
           [(1,1,1)]+zero[1:],[(15,0,1),(0,15,1)]+zero[2:]]
    cases.extend([[(rng.randrange(16),rng.randrange(16),rng.randrange(2)) for _ in range(6)] for _ in range(1000)])
    for clauses in cases:
        await load(dut,clauses);await check(dut,clauses)
    dut.ena.value=0;dut.uio_in.value=16;dut.ui_in.value=255
    await tick(dut)
    assert int(dut.uo_out.value)==0
    dut.ena.value=1
    await check(dut,cases[-1])
    dut.rst_n.value=0
    await tick(dut)
    dut.rst_n.value=1
    await check(dut,zero)
    dut._log.info("PASS 1004 loaded CNFs plus reset and enable checks")

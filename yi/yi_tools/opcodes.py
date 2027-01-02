"""The instruction sets of the two CPUs, as the source's readers sort them.

Mnemonics are upper case. Standard library only.
"""

from __future__ import annotations

import re

#: The 65816's mnemonics.
CPU = frozenset(
    "ADC AND ASL BCC BCS BEQ BIT BMI BNE BPL BRA BRK BRL BVC BVS CLC CLD CLI CLV "
    "CMP COP CPX CPY DEC DEX DEY EOR INC INX INY JML JMP JSL JSR LDA LDX LDY LSR "
    "MVN MVP NOP ORA PEA PEI PER PHA PHB PHD PHK PHP PHX PHY PLA PLB PLD PLP PLX "
    "PLY REP ROL ROR RTI RTL RTS SBC SEC SED SEI SEP STA STP STX STY STZ TAX TAY "
    "TCD TCS TDC TRB TSB TSC TSX TXA TXS TXY TYA TYX WAI WDM XBA XCE".split()
)
#: The SuperFX's mnemonics that the 65816 does not have.
SUPERFX_ONLY = frozenset(
    "ADD ALT1 ALT2 ALT3 ASR BGE BIC BLT CACHE CMODE COLOR DIV2 FMULT FROM GETB "
    "GETBH GETBL GETBS GETC HIB IBT IWT LDB LDW LEA LINK LJMP LM LMS LMULT LOB "
    "LOOP MERGE MOVE MOVES MULT NOT OR PLOT RAMB ROMB RPIX SBK SEX SM SMS STB STOP "
    "STW SUB SWAP TO UMULT WITH XOR".split()
)
#: Every mnemonic of either CPU.
INSTRUCTIONS = CPU | SUPERFX_ONLY

CPU_BRANCHES = frozenset("BRA BRL BCC BCS BEQ BNE BMI BPL BVC BVS".split())
#: Each followed by one delay-slot instruction.
SUPERFX_BRANCHES = frozenset("BRA BGE BLT BNE BEQ BPL BMI BCC BCS BVC BVS".split())
BRANCHES = CPU_BRANCHES | SUPERFX_BRANCHES

CALLS = frozenset("JSR JSL".split())
JUMPS = frozenset("JMP JML".split())

#: The register each load fills.
LOADS = {"LDA": "A", "LDX": "X", "LDY": "Y"}
STORES = frozenset("STA STX STY STZ".split())
#: What reads memory and writes it back.
MODIFIES = frozenset("INC DEC ASL LSR ROL ROR TSB TRB".split())
MEMORY_WRITES = STORES | MODIFIES

DATA_DIRECTIVES = frozenset("DB DW DL DD".split())

#: An operand that indexes the stack.
STACK_RELATIVE = re.compile(r",\s*[sS]\s*\)?(?:\s*,\s*[yY])?\s*$")

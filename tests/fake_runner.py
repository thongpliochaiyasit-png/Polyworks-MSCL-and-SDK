"""Stands in for PolyWorks in tests: reads the rendered macro and writes the files the contract expects."""
import re, sys
text = open(sys.argv[1], encoding="utf-8").read()
def val(key):
    m = re.search(rf"^# {key} (.+)$", text, re.M)
    return m.group(1).strip() if m else None
if val("FAIL"):
    open(val("STATUS"), "w").write("ERROR: simulated macro failure")
    sys.exit(0)
if val("CSV"):
    open(val("CSV"), "w").write("control,value,nominal,tol_low,tol_high\nDia,10.02,10,-0.05,0.05\nLen,50.2,50,-0.1,0.1\n")
if val("PDF"):
    open(val("PDF"), "wb").write(b"%PDF-1.4 fake")
open(val("STATUS"), "w").write("OK")

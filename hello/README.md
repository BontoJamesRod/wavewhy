# Smoke test: is your toolchain working?

```bash
cd hello
iverilog -g2012 -o sim tb.v counter.v && vvp sim
gtkwave wave.vcd        # or: surfer wave.vcd
```
In the viewer, add `tb.dut.count`. It should go 0, 1, 2, 3… after reset drops.

In VS Code you can also run **Terminal → Run Task → "Smoke test: simulate hello counter"**.

# Setup: Programs to Download

Pick your operating system. **Windows users: use WSL2.** Most EDA tools are Linux-first.

> **Native Windows also works** for everything WaveWhy needs (tested on Windows 11):
> ```powershell
> winget install astral-sh.uv Icarus.Verilog Ollama.Ollama
> # Icarus's silent install does not touch PATH: add C:\iverilog\bin and
> # C:\iverilog\gtkwave\bin to your user PATH, then open a new terminal.
> uv sync --all-extras
> uv run wavewhy doctor
> ollama pull qwen2.5-coder:7b     # ~4.7 GB; :3b (~1.9 GB) fits a 4 GB GPU fully
> ```
> If `winget install Ollama.Ollama` stalls (the installer is ~1.9 GB), download
> `OllamaSetup.exe` from the Ollama GitHub releases instead.
> yosys/verilator are optional and not needed on this path.

---

## Windows (recommended path: WSL2 + Ubuntu)

### 1. Install WSL2 + Ubuntu
Open **PowerShell as Administrator**:
```powershell
wsl --install -d Ubuntu-24.04
```
Restart, open "Ubuntu" from the Start menu, and create a username and password.

### 2. Install the EDA tools (inside Ubuntu)
```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y iverilog gtkwave yosys verilator git build-essential python3 python3-pip curl
```
Check that they installed:
```bash
iverilog -V | head -1     # expect Icarus Verilog version 12.x
yosys -V
verilator --version
```
> GTKWave opens a window. On Windows 11, WSL shows Linux GUI apps automatically (WSLg).

### 3. Install uv (Python manager)
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
source ~/.bashrc
uv --version
```

### 4. Install VS Code (on Windows, not inside WSL)
- Download from https://code.visualstudio.com
- Install these extensions:
  - **WSL** (Microsoft), so you can open WSL folders in VS Code
  - **Python** (Microsoft)
  - **Verilog-HDL/SystemVerilog/Bluespec SystemVerilog** (mshr-h), for syntax highlighting and linting
  - **Ruff** (Astral)
- In Ubuntu, `cd` into your project and run `code .`

### 5. Install Ollama (local LLM)
- Download the **Windows** installer from https://ollama.com. It's reachable from WSL at `http://localhost:11434`. If it isn't, install the Linux version inside WSL instead: `curl -fsSL https://ollama.com/install.sh | sh`
- Pull a coding model (check ollama.com/library for current options):
  ```bash
  ollama pull <coder-model-name>
  ollama run <coder-model-name> "Write a Verilog 4-bit counter"
  ```

### 6. Git + GitHub
```bash
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
```
Create a GitHub account if you don't have one. Optionally install the GitHub CLI: `sudo apt install gh`.

---

## macOS
```bash
# Homebrew: https://brew.sh
brew install icarus-verilog yosys verilator git uv
brew install --cask visual-studio-code ollama
```
For a waveform viewer, GTKWave is unreliable on newer macOS. Use **Surfer** (https://surfer-project.org) instead.

## Linux (Ubuntu/Debian)
Same as the Windows step 2 onward, minus WSL.

---

## Optional tools
| Tool | Why | When |
|---|---|---|
| **Surfer** waveform viewer | Modern alternative to GTKWave | Anytime |
| **Claude Code** or another AI coding assistant | Helps write the harness; reads `CLAUDE.md` | Weeks 1+ |
| **Anthropic / OpenAI API key** | Cloud LLM comparison | Week 5+ |
| **Docker** | Reproducible eval environment | Post-MVP |

## Datasets to download (Week 6)
- **VerilogEval** (NVIDIA): `git clone https://github.com/NVlabs/verilog-eval` provides correct reference designs plus testbenches for mutation. Check its license before redistributing anything.
- **RTLLM**: an extra set of reference designs.
- Later: **CVDP** for harder, more realistic designs.

## Verify the whole toolchain (5-minute smoke test)
Create `hello/counter.v`:
```verilog
module counter(input clk, input reset, output reg [3:0] count);
  always @(posedge clk) begin
    if (reset) count <= 0;
    else       count <= count + 1;
  end
endmodule
```
Create `hello/tb.v`:
```verilog
module tb;
  reg clk = 0, reset = 1;
  wire [3:0] count;
  counter dut(.clk(clk), .reset(reset), .count(count));
  always #5 clk = ~clk;
  initial begin
    $dumpfile("wave.vcd"); $dumpvars(0, tb);
    #12 reset = 0;
    #200 $finish;
  end
endmodule
```
Run it:
```bash
cd hello
iverilog -g2012 -o sim tb.v counter.v && vvp sim
gtkwave wave.vcd   # or: surfer wave.vcd
```
If you see `count` going 0, 1, 2, 3… in the viewer, you're ready. 🎉

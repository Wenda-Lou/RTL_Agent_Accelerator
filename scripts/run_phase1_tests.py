#!/usr/bin/env python3
"""Lint, elaborate, simulate, and capture Phase 1 directed bring-up evidence."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from tool_environment import ROOT, find_tool, tool_environment

OUTPUT_DIR = ROOT / "reports" / "generated" / "phase1"
WAVEFORM_DIR = ROOT / "reports" / "phase1" / "waveforms"
RTL_FILES = (
    "rtl/sync_fifo.sv",
    "rtl/int8_multiply_lanes.sv",
    "rtl/dot_product_add_tree.sv",
    "rtl/dot_product_top.sv",
)
FIFO_TESTBENCH = "verification/directed/tb_sync_fifo.sv"
TOP_TESTBENCH = "verification/directed/tb_dot_product_top.sv"
ARITHMETIC_TESTBENCH = "verification/directed/tb_arithmetic_datapath.sv"
WAVEFORM_TESTBENCH = "verification/directed/tb_phase1_waveforms.sv"


def _tail(text: str, lines: int = 24) -> str:
    stripped = text.strip()
    if not stripped:
        return "  (no output)"
    return "\n".join(f"  {line}" for line in stripped.splitlines()[-lines:])


def _version_of(executable: str, arguments: list[str]) -> str:
    try:
        completed = subprocess.run(
            [executable, *arguments],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=15,
            check=False,
            env=tool_environment(),
        )
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    lines = [
        line.strip()
        for line in (completed.stdout + "\n" + completed.stderr).splitlines()
        if line.strip()
    ]
    return lines[0][:160] if lines else "unknown"


def main() -> int:
    environment = tool_environment()
    required = ("verilator", "iverilog", "vvp", "yosys")
    executables = {name: find_tool(name, environment) for name in required}
    missing = [name for name, location in executables.items() if location is None]
    if missing:
        print("Missing required EDA tools: " + ", ".join(missing), file=sys.stderr)
        print(
            "Run `python scripts/setup_eda.py` on Windows, or put the pinned "
            "OSS CAD Suite tools on PATH.",
            file=sys.stderr,
        )
        return 2

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    WAVEFORM_DIR.mkdir(parents=True, exist_ok=True)
    checks: list[dict[str, object]] = []
    rtl_paths = [str(ROOT / relative) for relative in RTL_FILES]

    versions = {
        "python": sys.version.split()[0],
        "verilator": _version_of(executables["verilator"], ["--version"]),
        "iverilog": _version_of(executables["iverilog"], ["-V"]),
        "yosys": _version_of(executables["yosys"], ["-V"]),
    }
    print("Phase 1 directed bring-up checks (not full verification closure)")
    print("Tools:")
    for name, version in versions.items():
        print(f"  {name:<10} {version}")
    print()

    def run_check(
        name: str,
        command: list[str],
        *,
        cwd: Path = ROOT,
        expected_returncode: int | None = 0,
        required_text: str | None = None,
        show_output: bool = False,
    ) -> None:
        completed = subprocess.run(
            command,
            cwd=cwd,
            env=environment,
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
        )
        combined = completed.stdout + "\n" + completed.stderr
        log_path = OUTPUT_DIR / f"{name}.log"
        log_path.write_text(
            "$ " + " ".join(command) + "\n\n" + combined,
            encoding="utf-8",
        )

        if expected_returncode is None:
            failed = completed.returncode == 0
        else:
            failed = completed.returncode != expected_returncode
        if not failed and required_text is not None:
            failed = required_text not in combined
        if failed:
            print(f"[FAIL] {name}", file=sys.stderr)
            print(_tail(combined), file=sys.stderr)
            print(f"Log: {log_path.relative_to(ROOT)}", file=sys.stderr)
            raise SystemExit(1)

        checks.append(
            {
                "name": name,
                "command": command,
                "returncode": completed.returncode,
                "log": log_path.relative_to(ROOT).as_posix(),
                "status": "PASS",
            }
        )
        if show_output:
            for line in combined.splitlines():
                if "PASS" in line or "FAIL" in line or "latency" in line:
                    print(f"  {line}")
        else:
            print(f"[PASS] {name}")

    # 1. Lint the complete RTL for each top-level FIFO depth variant.
    for depth in (1, 3, 4):
        run_check(
            f"lint_depth_{depth}",
            [
                executables["verilator"],
                "--lint-only",
                "-Wall",
                "--top-module",
                "dot_product_top",
                f"-GFIFO_DEPTH={depth}",
                *rtl_paths,
            ],
        )

    # 2. Generic elaboration and synthesis check; no PPA claim is made.
    yosys_script = (
        "read_verilog -sv "
        + " ".join(RTL_FILES)
        + "; hierarchy -check -top dot_product_top; proc; opt; "
        "check -assert; synth -top dot_product_top; check -assert; stat"
    )
    run_check(
        "yosys_generic_synthesis",
        [executables["yosys"], "-p", yosys_script],
    )

    # 3. Unsupported FIFO parameters must fail elaboration with the named
    #    illegal-parameter guard.
    invalid_cases = {
        "invalid_fifo_depth_zero": (
            "invalid_fifo_depth_zero.sv",
            "module invalid_fifo_depth_zero;\n"
            "    logic clk, rst_n, in_valid, in_ready, out_valid, out_ready;\n"
            "    logic [17:0] in_data, out_data;\n"
            "    sync_fifo #(.DATA_WIDTH(18), .DEPTH(0)) u (\n"
            "        .clk(clk), .rst_n(rst_n), .in_valid(in_valid), "
            ".in_data(in_data), .in_ready(in_ready),\n"
            "        .out_valid(out_valid), .out_ready(out_ready), "
            ".out_data(out_data)\n"
            "    );\n"
            "endmodule\n",
        ),
        "invalid_fifo_width_zero": (
            "invalid_fifo_width_zero.sv",
            "module invalid_fifo_width_zero;\n"
            "    logic clk, rst_n, in_valid, in_ready, out_valid, out_ready;\n"
            "    logic [17:0] in_data, out_data;\n"
            "    sync_fifo #(.DATA_WIDTH(0), .DEPTH(4)) u (\n"
            "        .clk(clk), .rst_n(rst_n), .in_valid(in_valid), "
            ".in_data(in_data), .in_ready(in_ready),\n"
            "        .out_valid(out_valid), .out_ready(out_ready), "
            ".out_data(out_data)\n"
            "    );\n"
            "endmodule\n",
        ),
    }
    for check_name, (filename, source) in invalid_cases.items():
        wrapper = OUTPUT_DIR / filename
        wrapper.write_text(source, encoding="utf-8")
        run_check(
            check_name,
            [
                executables["iverilog"],
                "-g2012",
                "-s",
                filename.removesuffix(".sv"),
                "-o",
                str(OUTPUT_DIR / f"{check_name}.vvp"),
                str(ROOT / "rtl" / "sync_fifo.sv"),
                str(wrapper),
            ],
            expected_returncode=None,
            required_text="fifo_illegal_parameter",
        )

    # 4. FIFO directed tests: required depths plus a different data width.
    fifo_configs = ((1, 18), (3, 18), (4, 18), (3, 7))
    for depth, width in fifo_configs:
        name = f"fifo_depth_{depth}_width_{width}"
        image = OUTPUT_DIR / f"{name}.vvp"
        run_check(
            f"{name}_compile",
            [
                executables["iverilog"],
                "-g2012",
                "-s",
                "tb_sync_fifo",
                f"-DTEST_FIFO_DEPTH={depth}",
                f"-DTEST_FIFO_WIDTH={width}",
                "-o",
                str(image),
                str(ROOT / "rtl" / "sync_fifo.sv"),
                str(ROOT / FIFO_TESTBENCH),
            ],
        )
        run_check(
            name,
            [executables["vvp"], str(image)],
            required_text="FIFO PASS",
            show_output=True,
        )

    # 5. Module-level arithmetic datapath check.
    arithmetic_image = OUTPUT_DIR / "arithmetic_datapath.vvp"
    run_check(
        "arithmetic_datapath_compile",
        [
            executables["iverilog"],
            "-g2012",
            "-s",
            "tb_arithmetic_datapath",
            "-o",
            str(arithmetic_image),
            str(ROOT / "rtl" / "int8_multiply_lanes.sv"),
            str(ROOT / "rtl" / "dot_product_add_tree.sv"),
            str(ROOT / ARITHMETIC_TESTBENCH),
        ],
    )
    run_check(
        "arithmetic_datapath",
        [executables["vvp"], str(arithmetic_image)],
        required_text="ARITHMETIC PASS",
        show_output=True,
    )

    # 6. Full top-level directed tests for required FIFO depths.
    for depth in (1, 3, 4):
        name = f"top_depth_{depth}"
        image = OUTPUT_DIR / f"{name}.vvp"
        run_check(
            f"{name}_compile",
            [
                executables["iverilog"],
                "-g2012",
                "-s",
                "tb_dot_product_top",
                f"-DTEST_FIFO_DEPTH={depth}",
                "-o",
                str(image),
                *rtl_paths,
                str(ROOT / TOP_TESTBENCH),
            ],
        )
        run_check(
            name,
            [executables["vvp"], str(image)],
            required_text="TOP PASS",
            show_output=True,
        )

    # 7. Short waveform scenarios; VCDs are deliberately curated evidence.
    for mode in ("normal", "stalled"):
        image = OUTPUT_DIR / f"waveforms_{mode}.vvp"
        definitions = ["-DSTALLED_WAVE"] if mode == "stalled" else []
        run_check(
            f"waveforms_{mode}_compile",
            [
                executables["iverilog"],
                "-g2012",
                "-s",
                "tb_phase1_waveforms",
                *definitions,
                "-o",
                str(image),
                *rtl_paths,
                str(ROOT / WAVEFORM_TESTBENCH),
            ],
        )
        run_check(
            f"waveforms_{mode}",
            [executables["vvp"], str(image)],
            cwd=ROOT,
            required_text="WAVEFORM PASS",
            show_output=True,
        )
        vcd = WAVEFORM_DIR / f"{mode}.vcd"
        if not vcd.is_file() or vcd.stat().st_size == 0:
            raise SystemExit(f"Waveform evidence was not produced: {vcd}")
        # Icarus on Windows emits CRLF and a wall-clock date. Normalize the
        # text so the curated evidence has stable LF line endings and does not
        # churn solely because the tests were rerun at a different time.
        vcd_text = vcd.read_text(encoding="ascii").replace("\r\n", "\n")
        vcd_text = re.sub(
            r"\$date\n.*?\n\$end\n",
            "$date\n\tGenerated by scripts/run_phase1_tests.py\n$end\n",
            vcd_text,
            count=1,
            flags=re.DOTALL,
        )
        vcd.write_text(vcd_text, encoding="ascii", newline="\n")

    summary = {
        "status": "PASS",
        "scope": "Phase 1 directed bring-up only; not full verification closure",
        "tools": versions,
        "checks": checks,
    }
    (OUTPUT_DIR / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print()
    print(
        f"Phase 1 directed checks PASS: {len(checks)} checks recorded; "
        "waveforms regenerated."
    )
    print("This is directed bring-up evidence, not Phase 2 verification closure.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

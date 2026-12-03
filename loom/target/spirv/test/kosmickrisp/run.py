# Copyright 2026 The IREE Authors
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception

"""Runs Loom's numerical Vulkan baseline on the SDK's KosmicKrisp device."""

import argparse
import json
import os
import subprocess
from pathlib import Path

FAILURE_COUNTS = (
    "failed_sample_count",
    "failed_trial_count",
    "skipped_case_count",
    "skipped_scenario_count",
    "planning_issue_count",
)


def run_loom_test(command, env):
    try:
        return subprocess.run(
            command, env=env, check=True, stdout=subprocess.PIPE, text=True, timeout=90
        ).stdout
    except subprocess.CalledProcessError as error:
        raise SystemExit(f"{error}\n{error.stdout}") from error
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SystemExit(str(error)) from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--build-dir", type=Path, required=True, help="CMake build tree"
    )
    parser.add_argument(
        "--sdk", type=Path, required=True, help="Vulkan SDK macOS directory"
    )
    args = parser.parse_args()

    tool = args.build_dir.resolve() / "loom/src/loom/tools/loom-test/loom-test"
    sdk = args.sdk.resolve()
    loader = sdk / "lib/libvulkan.dylib"
    manifest = sdk / "share/vulkan/icd.d/libkosmickrisp_icd.json"
    for path in (tool, loader, manifest):
        if not path.is_file():
            parser.error(f"required file not found: {path}")

    # VK_DRIVER_FILES replaces discovery, including VK_ADD_DRIVER_FILES.
    env = dict(os.environ, VK_DRIVER_FILES=str(manifest))
    # macOS dyld search variables can override even an explicit loader path.
    env.pop("DYLD_LIBRARY_PATH", None)
    env.pop("DYLD_FALLBACK_LIBRARY_PATH", None)
    command = [
        str(tool),
        f"--vulkan_libvulkan_search_path={loader}",
        "--vulkan_sparse_binding=false",
        "--vulkan_sparse_residency=false",
    ]

    device_dump = run_loom_test([*command, "--dump_devices=vulkan"], env)
    lines = device_dump.splitlines()
    devices = [
        line.removeprefix("# ") for line in lines if line.startswith("# --device=")
    ]
    if len(devices) != 1 or "driver: KosmicKrisp" not in lines:
        raise SystemExit(f"Expected one KosmicKrisp Vulkan device.\n{device_dump}")
    print(devices[0], flush=True)
    for line in lines:
        if line.startswith(("name: ", "driver: ", "driver_info: ", "api: ")):
            print(line, flush=True)
    command += devices

    fixtures = Path(__file__).resolve().parent
    loom = fixtures.parents[3]
    tests = (
        (loom / "docs/examples/getting-started/first-kernel/saxpy.loom",),
        (fixtures.parent / "spirv_vulkan_hal_actual.loom",),
        (fixtures / "overlap_and_matrix.loom",),
        (fixtures / "scalar_and_loop.loom",),
        (
            loom / "src/loom/test/corpus/kernel/workgroup/reduce_partial.loom",
            "--case=workgroup_reduce_partial_33_values",
        ),
        (
            loom / "src/loom/test/corpus/numeric/matrix/tiled_matmul.loom",
            "--case=tiled_matmul_f32",
        ),
    )
    for source, *flags in tests:
        output = run_loom_test([*command, str(source), *flags], env)
        try:
            report = json.loads(output)
            samples = report["sample_count"]
            trials = report["trial_count"]
            failed = samples + trials == 0 or any(report[key] for key in FAILURE_COUNTS)
        except (ValueError, KeyError, TypeError) as error:
            raise SystemExit(
                f"Invalid loom-test report for {source}: {error}\n{output}"
            ) from error
        if failed:
            raise SystemExit(f"Baseline failed for {source}.\n{output}")
        print(f"PASS {source.name} ({samples} samples, {trials} trials)", flush=True)


if __name__ == "__main__":
    main()

# Vulkan API clients

Vulkan API clients are enabled by default independently of the Vulkan HAL.
Disable the API option with `-DIREE_ENABLE_VULKAN=OFF` in either configure
wrapper, or pass `--//build_tools/vulkan/config:enabled=false` to Bazel. Enabling
the Vulkan HAL also makes the API available; disabling all Vulkan clients
requires both the API option and HAL driver to be off.

The existing pinned Vulkan headers are exposed through
`//third_party:vulkan_headers`. API selection does not enable a HAL driver,
shader compiler, display system or physical-device requirement. Clients that
execute Vulkan operations use the loader available in their execution
environment. The Loom profile adapter only borrows query functions from its
caller and does not link or load a Vulkan loader.

For example, the raw profile test runs on the CPU with Vulkan HAL disabled:

```bash
iree-bazel-test --config=asan --config=loom-target-spirv \
  --//runtime/config/hal:drivers=task \
  //loom/binding/c/test/target/spirv:vulkan_test
```

`requirements/defs.bzl` owns `VULKAN_API` for compilation and
`VULKAN_DEVICE_RESOURCE` for tests needing a compatible device. Their semantic
IDs are `vulkan.api` and `vulkan.resource.device`. Component package policies
apply these requirements to their own callers. A CPU mock test needs the API
build requirement but no device run requirement. Physical-device serialization
is an explicit test policy separate from both requirements.

Tests establish the actual enabled features, queue capabilities and adapter
identity needed by their operations. A device resource label alone does not
establish external-memory compatibility with another API. A Vulkan test
importing a buffer allocated through D3D12 declares both APIs and both device
resources.

## Loom on Apple silicon

Run the numerical baseline on an Apple silicon Mac with macOS 26 or later.
It uses Loom's SPIR-V compiler and Vulkan HAL with KosmicKrisp, the Vulkan
driver that runs on Metal. The tested setup is LunarG Vulkan SDK **1.4.363.1**
on Apple M3 with macOS 26.6.2.

Install SDK 1.4.363.1 in a directory you own and leave the system-wide
installation option unchecked. The runner uses the loader and
`libkosmickrisp_icd.json` manifest in the installed SDK tree. Pass the SDK's
`macOS` directory as `--sdk`. See [LunarG's SDK downloads](https://vulkan.lunarg.com/sdk/home)
and [macOS installation instructions](https://vulkan.lunarg.com/doc/view/latest/mac/getting_started.html#install-the-sdk).

With Python 3.12 or newer, CMake 3.26 or newer, Ninja, and Xcode or Command
Line Tools available, run these commands from the repository root.

```bash
cmake -S . -B build/kosmickrisp -G Ninja \
  -DCMAKE_BUILD_TYPE=Release \
  -DLIBHRX_BUILD=OFF -DIREE_HAL_DRIVER_AMD=OFF \
  -DIREE_HAL_DRIVER_VULKAN=ON -DLOOM_TARGET_ALL_SPIRV=ON \
  -DIREE_BUILD_TESTS=OFF -DIREE_BUILD_BENCHMARKS=OFF
cmake --build build/kosmickrisp --target loom-test
python3 loom/target/spirv/test/kosmickrisp/run.py \
  --build-dir build/kosmickrisp --sdk "$HOME/VulkanSDK/1.4.363.1/macOS"
```

The runner loads Vulkan from that SDK and sets `VK_DRIVER_FILES` to its
KosmicKrisp manifest for each invocation. It queries `loom-test` for the
physical device, prints its name and driver build, and selects it by UUID.
Both Vulkan sparse-memory flags are disabled because KosmicKrisp uses dense
buffers for this baseline.

The suite checks SAXPY, the SPIR-V Vulkan HAL fixtures, overlapping buffers,
scalar arguments and binding offsets, loop-carried arithmetic, partial
workgroup reduction, and tiled matrix multiplication. Each entry must execute
at least one numerical sample or trial. Any failed check, skip, or planning
issue makes the command exit nonzero.

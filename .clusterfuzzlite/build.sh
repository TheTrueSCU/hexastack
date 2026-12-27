#!/bin/bash -eu

export PYDANTIC_DISABLE_PLUGINS=1

# Find and compile all Atheris fuzz harnesses across packages.
# Only pass --collect-all grpc_tools to the protobuf compiler harness so the
# other harnesses do not pay PyInstaller bundling overhead for gRPC codegen.
for fuzzer in $(find packages -name 'test_fuzz_*.py' | sort); do
    fuzzer_basename=$(basename -s .py "$fuzzer")
    if [ -n "${FUZZ_TARGET:-}" ] && [ "$fuzzer_basename" != "$FUZZ_TARGET" ]; then
        continue
    fi
    if [ "$fuzzer_basename" = "test_fuzz_proto_compiler" ]; then
        compile_python_fuzzer "$fuzzer" --collect-all grpc_tools
    else
        compile_python_fuzzer "$fuzzer"
    fi
    sed -i '2i export PYDANTIC_DISABLE_PLUGINS=1' "$OUT/$fuzzer_basename"
done

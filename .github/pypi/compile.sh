#!/bin/bash
# Copyright (c) Meta Platforms, Inc. and affiliates.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

# Compiles fbthrift and its dependencies into the PyPI wheel. Runs inside the
# image that Containerfile describes, with no network. The wheel goes to /dist.
set -euo pipefail

# Some files need about 3 GiB to compile, so allow one job per 4 GiB. A
# container's memory limit is not in /proc/meminfo.
memory=$(awk '/^MemTotal/ {print $2 * 1024}' /proc/meminfo)
limit=$(cat /sys/fs/cgroup/memory.max 2>/dev/null || echo max)
if [[ $limit != max && $limit -lt $memory ]]; then memory=$limit; fi
jobs=$((memory / 4294967296))
if [[ $jobs -gt $(nproc) ]]; then jobs=$(nproc); fi
if [[ $jobs -lt 1 ]]; then jobs=1; fi
JOBS=${JOBS:-$jobs}
export CMAKE_BUILD_PARALLEL_LEVEL=$JOBS
echo "fbthrift $VERSION with $JOBS jobs"

# A machine may have no libatomic.so.1, and auditwheel does not bundle it, so
# link the compiler's static copy.
atomic=$(gcc -print-file-name=libatomic.a)
[[ -f $atomic ]] || { echo "no static libatomic" >&2; exit 1; }

# AlmaLinux 8 keeps Boost 1.69's headers in their own folder. mvfst needs only
# the headers, and folly's Boost libraries are optional.
defines=$(printf '{"Python3_EXECUTABLE": "%s", "BOOST_INCLUDEDIR": "%s", "OPENSSL_ROOT_DIR": "/usr/local", "ATOMIC_LIBRARY": "%s", "THRIFT_PYTHON_PYPI_VERSION": "%s"}' \
  "$(command -v python)" /usr/include/boost169 "$atomic" "$VERSION")

# The default build type keeps debug symbols, which make the wheel 15 times
# larger.
$GETDEPS build --no-tests --build-type Release --num-jobs="$JOBS" \
  --extra-cmake-defines "$defines" \
  --src-dir=fbthrift-python:/src/fbthrift fbthrift-python

mapfile -t wheels < <(find /scratch -path '*dist_self_contained*' -name '*.whl')
[[ ${#wheels[@]} -eq 1 ]] || { echo "expected one wheel: ${wheels[*]}" >&2; exit 1; }
python "$(dirname "$0")/wheel_contents.py" "${wheels[0]}" /dist
